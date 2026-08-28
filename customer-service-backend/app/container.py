"""Explicit application composition root."""

from __future__ import annotations

from dataclasses import dataclass

from app.engine.chitchat.service import ChitchatService, OpenAIChitchatService
from app.engine.conversation import ConversationEngine
from app.engine.knowledge.service import KnowledgeService
from app.engine.planning.openai import OpenAIPlanner
from app.engine.planning.rule import RuleBasedPlanner
from app.engine.planning.validator import PlanValidator
from app.engine.task.actions.education import build_education_action_registry
from app.engine.task.definitions import FlowRegistry
from app.engine.task.engine import TaskEngine
from app.infrastructure.clients.edu_data import EduDataClient
from app.infrastructure.config import Settings
from app.infrastructure.database import Database
from app.repositories.sqlalchemy import SqlAlchemyConversationRepository
from app.services.business_objects import BusinessObjectService
from app.services.conversation import ConversationService


@dataclass(slots=True)
class AppContainer:
    settings: Settings
    database: Database
    edu_data: EduDataClient
    business_object_service: BusinessObjectService
    conversation_service: ConversationService


def build_container(settings: Settings) -> AppContainer:
    database = Database(settings.database_url)
    edu_data = EduDataClient(
        settings.edu_data_base_url,
        timeout_seconds=settings.edu_data_timeout_seconds,
    )
    flows = FlowRegistry.load(settings.flow_dir)
    fallback_planner = RuleBasedPlanner()
    chitchat = ChitchatService()
    if settings.planner_provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("PLANNER_PROVIDER=openai 时必须配置 OPENAI_API_KEY")
        planner = OpenAIPlanner(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            flows=flows,
            base_url=settings.openai_base_url,
            fallback=fallback_planner,
        )
        chitchat = OpenAIChitchatService(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            fallback=chitchat,
        )
    else:
        planner = fallback_planner

    task_engine = TaskEngine(
        flows,
        build_education_action_registry(),
        edu_data,
    )
    engine = ConversationEngine(
        planner=planner,
        validator=PlanValidator(flows.flow_ids, settings.plan_min_confidence),
        task_engine=task_engine,
        knowledge=KnowledgeService(edu_data),
        chitchat=chitchat,
    )
    repository = SqlAlchemyConversationRepository(database.session_factory)
    return AppContainer(
        settings=settings,
        database=database,
        edu_data=edu_data,
        business_object_service=BusinessObjectService(edu_data),
        conversation_service=ConversationService(repository, engine),
    )
