"""An opaque Redis wakeup is optional. Lease ownership is always checked in PG."""
import logging
import os
import time
from app.integrations.workflows import triggers
from app.integrations.workflows import jobs,runner


def main():
    if os.getenv("EB_WORKFLOWS_ENABLED")!="1" or os.getenv("EB_CONNECTIONS_ENABLED")!="1":
        raise RuntimeError("Workflow execution disabled")
    while True:
        try:
            try:
                queue=jobs.queue()
                message=queue.reserve(timeout=2)
            except Exception:
                message=None
                time.sleep(2)
            job=jobs.claim(message.payload["id"]) if message else None
            if message:
                queue.ack(message.request_id)
            job=job or jobs.claim()
            if job:
                runner.execute(job)
            triggers.tick()
            if os.getenv("EB_HTTP_SELF_SERVICE_ENABLED")=="1":
                from app.integrations.workflows import http_pipeline
                http_pipeline.tick()
        except Exception as exc:
            logging.error("Workflow worker failure: %s",type(exc).__name__)
            time.sleep(3)


if __name__=="__main__":
    main()
