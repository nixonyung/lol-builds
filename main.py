import asyncio
from itertools import chain
from typing import NamedTuple

from mylib.httpx import AsyncLimiter, Fetcher
from mylib.logging import get_logger
from mylib.markdown import md
from mylib.pathlib import write_text
from mylib.pydantic import BaseModel, BaseSettings, CliFlag, Env, Field, read_json, write_json
from mylib.pyyaml import read_yaml
from mylib.tqdm import tqdm_gather


class Settings(BaseSettings):
    outputs_dir: Env[str]
    assets_dir: Env[str]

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
            cache_path=f"{settings.outputs_dir}/versions.json",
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
        ) = await tqdm_gather(
            *(
                fetcher.get(
                    f"/cdn/{version}/data/{settings.api_lang}/champion.json",
                    cache_path=f"{settings.outputs_dir}/{version}/champions_raw.json",
                    schema=Champions,
                ),
                fetcher.get(
                    f"/cdn/{version}/data/{settings.api_lang}/item.json",
                    cache_path=f"{settings.outputs_dir}/{version}/items_raw.json",
                    schema=Items,
                ),
                fetcher.get(
                    f"/cdn/{version}/data/{settings.api_lang}/runesReforged.json",
                    cache_path=f"{settings.outputs_dir}/{version}/runes_raw.json",
                    schema=list[RuneStyle],
                ),
            ),
            progress_desc="fetching listings",
        )
        write_json(champions_raw, f"{settings.outputs_dir}/{version}/champions_parsed.json")
        write_json(items_raw, f"{settings.outputs_dir}/{version}/items_parsed.json")
        write_json(runes_raw, f"{settings.outputs_dir}/{version}/runes_parsed.json")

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
        write_json(dict(champions.values()), f"{settings.outputs_dir}/{version}/champions.json")
        write_json(dict(items.values()), f"{settings.outputs_dir}/{version}/items.json")
        write_json(dict(runes.values()), f"{settings.outputs_dir}/{version}/runes.json")

        await tqdm_gather(
            *(
                fetcher.get(
                    url,
                    cache_path=f"{settings.outputs_dir}/{version}/{path}",
                )
                for (url, (_, path)) in chain(
                    champions.items(),
                    items.items(),
                    runes.items(),
                )
            ),
            progress_desc="fetching icons",
        )

    return version


def render_builds():
    ChampClass = str
    ChampName = str

    class Build(NamedTuple):
        items: list[str]
        runes: list[str]

    all_builds = read_yaml(
        f"{settings.assets_dir}/builds.yaml",
        dict[
            ChampClass,
            dict[ChampName, Build],
        ],
    )

    champion_icons = read_json(f"{settings.outputs_dir}/{version}/champions.json", dict[str, str])
    item_icons = read_json(f"{settings.outputs_dir}/{version}/items.json", dict[str, str])
    rune_icons = read_json(f"{settings.outputs_dir}/{version}/runes.json", dict[str, str])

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
                                md.image(name, f"{version}/{champion_icons[name]}"),
                                md.join(
                                    md.image(it, f"{version}/{item_icons[it]}")
                                    for it in b.items
                                    if it
                                ),
                                md.join(
                                    md.image(r, f"{version}/{rune_icons[r]}") for r in b.runes if r
                                ),
                            ]
                            for name, b in builds.items()
                        ],
                    ),
                )
            ),
            "\n\n",
        ),
        log.ic(f"{settings.outputs_dir}/builds.md"),
    )


if __name__ == "__main__":
    log = get_logger()

    settings = Settings.load()
    log.ic(settings)

    version = asyncio.run(fetch_icons())
    log.ic(version)

    render_builds()
