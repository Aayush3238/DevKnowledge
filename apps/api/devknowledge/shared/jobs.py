"""ARQ job enqueueing.

redis.asyncio.Redis does not have enqueue_job — that method lives on arq.connections.ArqRedis.
The API keeps an ArqRedis pool on app.state and uses it for every enqueue.
"""

from __future__ import annotations

from arq.connections import ArqRedis


async def enqueue(arq_redis: ArqRedis, function: str, job_id: str) -> str | None:
    job = await arq_redis.enqueue_job(function, job_id)
    return job.job_id if job is not None else None
