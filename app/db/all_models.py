"""Import all models here so Alembic can see them."""

from app.modules.applications.models import Application  # noqa: F401
from app.modules.auth.models import User  # noqa: F401
from app.modules.exams.models import Exam, ExamAttempt, ExamQuestion  # noqa: F401
from app.modules.interviews.models import Interview, TermsAcceptance  # noqa: F401
from app.modules.jobs.models import Job  # noqa: F401
from app.modules.knowledge.models import KnowledgeChunk  # noqa: F401
from app.modules.notifications.models import EmailOutbox  # noqa: F401
from app.modules.posts.models import JobPost  # noqa: F401
from app.modules.screening.models import ScreeningResult  # noqa: F401
