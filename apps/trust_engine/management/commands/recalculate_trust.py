from django.core.management.base import BaseCommand

from apps.trust_engine.models import Trigger
from apps.trust_engine.services import recalculate
from apps.workers.models import WorkerProfile


class Command(BaseCommand):
    help = "Recalculate the Trust Score of every worker (or of the given worker ids)."

    def add_arguments(self, parser):
        parser.add_argument("worker_ids", nargs="*", type=int)

    def handle(self, *args, worker_ids=None, **options):
        qs = WorkerProfile.objects.all()
        if worker_ids:
            qs = qs.filter(pk__in=worker_ids)
        for worker in qs:
            row = recalculate(worker, trigger=Trigger.MANUAL, notify_worker=False)
            shown = row.score if row.score is not None else f"Not Enough Data Yet ({row.jobs_considered} of 3)"
            self.stdout.write(f"{worker.display_name}: {shown}")
        self.stdout.write(self.style.SUCCESS(f"Recalculated {qs.count()} worker(s)."))
