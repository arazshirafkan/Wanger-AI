import uuid
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from wanger_ai.core.errors import AppError
from wanger_ai.modules.access.api import Access, AuthorizedCall
from wanger_ai.modules.gateway.api import GenerationRequest, Message, ModelGateway, Role
from wanger_ai.modules.inference.service import Command, GenerationService
from wanger_ai.modules.prompts.api import PromptCatalog, UnknownPrompt, WrongVariables

Text = Annotated[str, Field(min_length=1, max_length=100_000)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MessageIn(_In):
    role: Role
    content: Text


class PromptIn(_In):
    id: Annotated[str, Field(max_length=64)]
    version: Annotated[int, Field(ge=1, description="Omit for the current version")] | None = None
    variables: Annotated[dict[str, Text], Field(max_length=50)] = {}


class GenerationIn(_In):
    """Either `messages` or `prompt`. There is no field for a person: only a verified context names one."""

    model: Annotated[str, Field(max_length=200, description="Omit for the default model")] | None = None
    messages: Annotated[list[MessageIn], Field(min_length=1, max_length=100)] | None = None
    prompt: PromptIn | None = None
    max_output_tokens: Annotated[int, Field(ge=1, le=32_000)] = 1_024

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if (self.messages is None) == (self.prompt is None):
            raise ValueError("send either messages or prompt")
        if self.messages and self.messages[-1].role != "user":
            raise ValueError("the last message must be from the user")
        return self


class ModelOut(BaseModel):
    id: str
    provider: str
    mock: bool


class ModelsOut(BaseModel):
    default: str
    models: list[ModelOut]


class UsageOut(BaseModel):
    input_tokens: int | None
    output_tokens: int | None


class PromptOut(BaseModel):
    id: str
    version: int


class GenerationOut(BaseModel):
    id: uuid.UUID
    model: ModelOut
    text: str
    finish_reason: Literal["stop", "length", "refused", "other"]
    usage: UsageOut | None
    prompt: PromptOut | None
    credits_charged: int


class OperationOut(BaseModel):
    id: uuid.UUID
    status: str


def router(
    access: Access,
    gateway: ModelGateway,
    prompts: PromptCatalog,
    service: GenerationService,
    default_model: str,
) -> APIRouter:
    routes = APIRouter(prefix="/api/v1", tags=["Generation"])

    async def authorized(request: Request) -> AuthorizedCall:
        headers = request.headers
        return await access.authorize(
            headers.getlist("authorization"), headers.getlist("wanger-user-context")
        )

    Call = Annotated[AuthorizedCall, Depends(authorized)]

    def command(body: GenerationIn) -> Command:
        used = None
        messages: tuple[Message, ...]
        if body.prompt:
            try:
                rendered = prompts.render(body.prompt.id, body.prompt.version, body.prompt.variables)
            except UnknownPrompt:
                raise AppError(404, "unknown_prompt", "This prompt or version does not exist") from None
            except WrongVariables:
                raise AppError(422, "wrong_variables", "The variables do not match the prompt") from None
            used = rendered.id, rendered.version
            messages = (Message("system", rendered.system), Message("user", rendered.user))
        else:
            messages = tuple(Message(m.role, m.content) for m in body.messages or ())
        request = GenerationRequest(body.model or default_model, messages, body.max_output_tokens)
        return Command(request, used, body.model_dump_json().encode())

    @routes.get("/models")
    async def models(call: Call) -> ModelsOut:
        found = [ModelOut(id=m.id, provider=m.provider, mock=m.mock) for m in gateway.models()]
        return ModelsOut(default=default_model, models=found)

    @routes.post("/generations")
    async def generate(
        body: GenerationIn,
        call: Call,
        idempotency_key: Annotated[
            str | None, Header(min_length=8, max_length=120, pattern=r"^[\x21-\x7e]+$")
        ] = None,
    ) -> GenerationOut:
        todo = command(body)
        outcome = await service.generate(call, todo, idempotency_key)
        model, answer = outcome.result.model, outcome.result.answer
        return GenerationOut(
            id=outcome.id,
            model=ModelOut(id=model.id, provider=model.provider, mock=model.mock),
            text=answer.text,
            finish_reason=answer.finish_reason,
            usage=UsageOut(input_tokens=answer.usage.input_tokens, output_tokens=answer.usage.output_tokens)
            if answer.usage
            else None,
            prompt=PromptOut(id=todo.prompt[0], version=todo.prompt[1]) if todo.prompt else None,
            credits_charged=outcome.credits_charged,
        )

    @routes.get("/generations/{operation_id}")
    async def status(operation_id: uuid.UUID, call: Call) -> OperationOut:
        """State of a person's operation. The text is not stored."""
        found = await service.operations.find(call.user, operation_id) if call.user else None
        if found is None:
            raise AppError(404, "not_found", "not found")
        return OperationOut(id=found.id, status=found.status)

    return routes
