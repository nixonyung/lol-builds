import asyncio
from itertools import chain
from pathlib import Path

from mylib.httpx import AsyncClient, AsyncLimiter, Fetcher
from mylib.pydantic import BaseModel, Field, dump_json
from mylib.tqdm import tqdm_gather
from pydantic_settings import BaseSettings, CliImplicitFlag

API_BASE = "https://ddragon.leagueoflegends.com"
LANG = "en_US"
MAX_CONCURRENT_REQUESTS = 20
TIMEOUT = 30

OUTPUTS_DIR = Path("outputs")


class Settings(BaseSettings, cli_parse_args=True, cli_kebab_case=True):
    force: CliImplicitFlag[bool] = False


class Champions(BaseModel):
    class Champion(BaseModel):
        class Image(BaseModel):
            full: str

        name: str
        image: Image

    data: dict[str, Champion]


class Items(BaseModel):
    class Item(BaseModel):
        class Image(BaseModel):
            full: str

        class Gold(BaseModel):
            purchasable: bool

        class Maps(BaseModel):
            summoners_rift: bool = Field(default=False, alias="11")

        name: str
        image: Image
        gold: Gold
        maps: Maps

    data: dict[str, Item]


class RuneStyle(BaseModel):
    class Slot(BaseModel):
        class Rune(BaseModel):
            name: str
            icon: str

        runes: list[Rune]

    name: str
    icon: str
    slots: list[Slot]


async def main():
    settings = Settings()  # pyright: ignore[reportCallIssue]

    async with Fetcher(
        client=AsyncClient(base_url=API_BASE, timeout=TIMEOUT),
        limiter=AsyncLimiter(max_rate=MAX_CONCURRENT_REQUESTS, time_period=1),
        overwrite_cache=settings.force,
    ) as fetcher:
        versions = await fetcher(
            lambda c: c.get("/api/versions.json"),
            cache=OUTPUTS_DIR / "versions.json",
            schema=list[str],
        )
        version = versions[0]
        print(version)

        (
            champions_raw,
            items_raw,
            runes_raw,
        ) = await tqdm_gather(
            *(
                fetcher(
                    lambda c: c.get(f"/cdn/{version}/data/{LANG}/champion.json"),
                    cache=f"{OUTPUTS_DIR}/{version}/champions_raw.json",
                    schema=Champions,
                ),
                fetcher(
                    lambda c: c.get(f"/cdn/{version}/data/{LANG}/item.json"),
                    cache=f"{OUTPUTS_DIR}/{version}/items_raw.json",
                    schema=Items,
                ),
                fetcher(
                    lambda c: c.get(f"/cdn/{version}/data/{LANG}/runesReforged.json"),
                    cache=f"{OUTPUTS_DIR}/{version}/runes_raw.json",
                    schema=list[RuneStyle],
                ),
            ),
            progress_desc="fetching listings",
        )
        dump_json(champions_raw, OUTPUTS_DIR / version / "champions_parsed.json")
        dump_json(items_raw, OUTPUTS_DIR / version / "items_parsed.json")
        dump_json(runes_raw, OUTPUTS_DIR / version / "runes_parsed.json")

        champions = {
            f"/cdn/{version}/img/champion/{c.image.full}": (c.name, f"champions/{c.image.full}")
            for c in champions_raw.data.values()
        }
        items = {
            f"/cdn/{version}/img/item/{it.image.full}": (it.name, f"items/{it.image.full}")
            for id, it in items_raw.data.items()
            if len(id) == 4 and it.maps.summoners_rift and it.gold.purchasable
        }
        runes = {
            f"/cdn/img/{s.icon}": (s.name, f"runes/{s.icon.rsplit('/', maxsplit=1)[-1]}")
            for s in runes_raw
        } | {
            f"/cdn/img/{r.icon}": (r.name, f"runes/{r.icon.rsplit('/', maxsplit=1)[-1]}")
            for style in runes_raw
            for slot in style.slots
            for r in slot.runes
        }
        dump_json(
            {c[0]: c[1] for c in champions.values()}, OUTPUTS_DIR / version / "champions.json"
        )
        dump_json({it[0]: it[1] for it in items.values()}, OUTPUTS_DIR / version / "items.json")
        dump_json({r[0]: r[1] for r in runes.values()}, OUTPUTS_DIR / version / "runes.json")

        await tqdm_gather(
            *(
                fetcher(
                    lambda client, url=url: client.get(url),
                    cache=OUTPUTS_DIR / version / path,
                )
                for (url, (_, path)) in chain(
                    champions.items(),
                    items.items(),
                    runes.items(),
                )
            ),
            progress_desc="fetching icons",
        )


if __name__ == "__main__":
    asyncio.run(main())
