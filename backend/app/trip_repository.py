"""Trip queries and writes. The caller owns the transaction."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trip import Trip, TripNode


async def list_by_user(db: AsyncSession, user_id: int) -> list[Trip]:
    query = select(Trip).where(Trip.user_id == user_id).order_by(Trip.id.desc())
    return list((await db.execute(query)).scalars().all())


async def find_by_id(db: AsyncSession, trip_id: int) -> Trip | None:
    return (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one_or_none()


async def list_nodes(db: AsyncSession, trip_id: int) -> list[TripNode]:
    query = select(TripNode).where(TripNode.trip_id == trip_id)
    return list((await db.execute(query)).scalars().all())


async def insert(db: AsyncSession, trip: Trip, nodes: list[TripNode]) -> None:
    db.add(trip)
    await db.flush()
    for node in nodes:
        node.trip_id = trip.id
        db.add(node)
    await db.flush()


async def delete(db: AsyncSession, trip: Trip) -> None:
    await db.delete(trip)
