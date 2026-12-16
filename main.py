import asyncio
from enum import StrEnum, auto
from itertools import chain
from typing import Any, NamedTuple

from mylib.httpx import AsyncLimiter, Fetcher
from mylib.logging import get_logger
from mylib.markdown import md
from mylib.pathlib import write_text
from mylib.pydantic import BaseModel, BaseSettings, CliFlag, Env, Field, write_json
from mylib.pyyaml import read_yaml


class CacheStage(StrEnum):
    @staticmethod
    def _generate_next_value_(name: str, start: int, count: int, last_values: list[Any]) -> str:
        return f"{count + 1:02d}_{name.lower()}"

    RAW = auto()
    PARSED = auto()
    INDEX = auto()


class Settings(BaseSettings):
    data_dir: Env[str]
    output_dir: Env[str]

    api_base: Env[str]
    api_lang: Env[str]
    rate_limit_per_second: Env[int]

    force: CliFlag = False


async def fetch_icons():
    async with Fetcher(
        base_url=settings.api_base,
        rate_limiter=AsyncLimiter(max_rate=settings.rate_limit_per_second, time_period=1),
        overwrite_cache=settings.force,
    ) as fetcher:
        versions = await fetcher.get(
            "/api/versions.json",
            cache_path=f"{settings.output_dir}/versions.json",
            schema=list[str],
        )
        version = versions[0]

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

        (
            champions_raw,
            items_raw,
            runes_raw,
        ) = await log.gather(
            *(
                fetcher.get(
                    f"/cdn/{version}/data/{settings.api_lang}/champion.json",
                    cache_path=f"{settings.output_dir}/cache/{version}/{CacheStage.RAW}/champions.json",
                    schema=Champions,
                ),
                fetcher.get(
                    f"/cdn/{version}/data/{settings.api_lang}/item.json",
                    cache_path=f"{settings.output_dir}/cache/{version}/{CacheStage.RAW}/items.json",
                    schema=Items,
                ),
                fetcher.get(
                    f"/cdn/{version}/data/{settings.api_lang}/runesReforged.json",
                    cache_path=f"{settings.output_dir}/cache/{version}/{CacheStage.RAW}/runes.json",
                    schema=list[RuneStyle],
                ),
            ),
            progress_desc="fetching listings",
        )
        write_json(
            champions_raw,
            f"{settings.output_dir}/cache/{version}/{CacheStage.PARSED}/champions.json",
        )
        write_json(
            items_raw,
            f"{settings.output_dir}/cache/{version}/{CacheStage.PARSED}/items.json",
        )
        write_json(
            runes_raw,
            f"{settings.output_dir}/cache/{version}/{CacheStage.PARSED}/runes.json",
        )

        # use dict to unique by url
        champions = {
            f"/cdn/{version}/img/champion/{c.image.full}": (
                c.name,
                f"champions/{c.image.full}",
            )
            for c in champions_raw.data.values()
        }
        items = {
            f"/cdn/{version}/img/item/{it.image.full}": (
                it.name,
                f"items/{it.image.full}",
            )
            for id, it in items_raw.data.items()
            if len(id) == 4 and it.maps.summoners_rift and it.gold.purchasable
        }
        runes = {
            f"/cdn/img/{s.icon}": (
                s.name,
                f"runes/{s.icon.rsplit('/', maxsplit=1)[-1]}",
            )
            for s in runes_raw
        } | {
            f"/cdn/img/{r.icon}": (
                r.name,
                f"runes/{r.icon.rsplit('/', maxsplit=1)[-1]}",
            )
            for style in runes_raw
            for slot in style.slots
            for r in slot.runes
        }

        champions_index = dict(champions.values())
        items_index = dict(items.values())
        runes_index = dict(runes.values())
        write_json(
            champions_index,
            f"{settings.output_dir}/cache/{version}/{CacheStage.INDEX}/champions.json",
        )
        write_json(
            items_index,
            f"{settings.output_dir}/cache/{version}/{CacheStage.INDEX}/items.json",
        )
        write_json(
            runes_index,
            f"{settings.output_dir}/cache/{version}/{CacheStage.INDEX}/runes.json",
        )

        await log.gather(
            *(
                fetcher.get(
                    url,
                    cache_path=f"{settings.output_dir}/assets/{version}/{path}",
                )
                for (url, (_, path)) in chain(
                    champions.items(),
                    items.items(),
                    runes.items(),
                )
            ),
            progress_desc="fetching icons",
        )

    return (
        version,
        champions_index,
        items_index,
        runes_index,
    )


def render_builds():
    ChampClass = str
    ChampName = str

    class Build(NamedTuple):
        items: list[str]
        runes: list[str]

    all_builds = read_yaml(
        f"{settings.data_dir}/builds.yaml",
        dict[
            ChampClass,
            dict[ChampName, Build],
        ],
    )

    write_text(
        md.join(
            (
                part
                for cls, builds in all_builds.items()
                for part in (
                    md.bold(cls),
                    md.table(
                        ["", "", ""],
                        [
                            [
                                md.image(name, f"assets/{version}/{champions_index[name]}"),
                                md.join(
                                    md.image(it, f"assets/{version}/{items_index[it]}")
                                    for it in b.items
                                    if it
                                ),
                                md.join(
                                    md.image(r, f"assets/{version}/{runes_index[r]}")
                                    for r in b.runes
                                    if r
                                ),
                            ]
                            for name, b in builds.items()
                        ],
                    ),
                )
            ),
            "\n\n",
        ),
        log.inspect(f"{settings.output_dir}/builds.md"),
    )


if __name__ == "__main__":
    log = get_logger()
    settings = Settings.load()
    log.inspect(settings)

    (
        version,
        champions_index,
        items_index,
        runes_index,
    ) = asyncio.run(fetch_icons())
    log.inspect(version)

    render_builds()
