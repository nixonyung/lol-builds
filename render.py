from pathlib import Path

from pydantic import TypeAdapter
from tabulate import tabulate

OUTPUTS_DIR = Path("outputs")
VERSION = "16.24.1"


BUILDS: dict[str, tuple[list[str], list[str]]] = {
    # AD bruisers
    "Fiora": (
        [
            "Ravenous Hydra",
            "Trinity Force",
        ],
        [
            "Grasp of the Undying",
            "Demolish",
            "Conditioning",
            "Overgrowth",
            "Legend: Alacrity",
            "Last Stand",
        ],
    ),
    "Rek'Sai": (
        [
            "Titanic Hydra",
            "Plated Steelcaps",
            "Black Cleaver",
            "Spear of Shojin",
            "Death's Dance",
            "Overlord's Bloodmail",
        ],
        [
            "Conqueror",
            "Triumph",
            "Legend: Alacrity",
            "Last Stand",
            "Second Wind",
            "Unflinching",
        ],
    ),
    # AP ult-first
    "Aurora": (
        [
            "Malignance",
            "Sorcerer's Shoes",
            "Shadowflame",
            "Rabadon's Deathcap",
            "Void Staff",
            "Stormsurge",
        ],
        [
            "Dark Harvest",
            "Sudden Impact",
            "Grisly Mementos",
            "Ultimate Hunter",
            "Presence of Mind",
            "Cut Down",
        ],
    ),
    # Tanks
    "Sion": (
        [
            "Sunfire Aegis",
            "Mercury's Treads",
            "Unending Despair",
            "Heartsteel",
            "Overlord's Bloodmail",
            "Warmog's Armor",
        ],
        [
            "Grasp of the Undying",
            "Demolish",
            "Conditioning",
            "Overgrowth",
            "Cash Back",
            "Approach Velocity",
        ],
    ),
    "Poppy": (
        [
            "Sunfire Aegis",
            "Mercury's Treads",
            "Black Cleaver",
            "Heartsteel",
            "Winter's Approach",
            "Overlord's Bloodmail",
        ],
        [
            "Grasp of the Undying",
            "Demolish",
            "Conditioning",
            "Overgrowth",
        ],
    ),
    "Malphite": (
        [
            "Nashor's Tooth",
            "Frozen Heart",
            "Mercury's Treads",
            "Jak'Sho, The Protean",
            "Randuin's Omen",
            "Protoplasm Harness",
        ],
        [
            "Grasp of the Undying",
            "Demolish",
            "Conditioning",
            "Unflinching",
            "Presence of Mind",
            "Legend: Haste",
        ],
    ),
}


def to_markdown_image(
    name: str,
    icon_path: str,
    size: int = 32,
):
    return f'<img src="{VERSION}/{icon_path}" style="width:{size}px; height:{size}px; max-width:none;">'


if __name__ == "__main__":
    dict_adapter = TypeAdapter(dict[str, str])

    champion_icons = dict_adapter.validate_json(
        (OUTPUTS_DIR / f"{VERSION}/champions.json").read_bytes()
    )
    item_icons = dict_adapter.validate_json((OUTPUTS_DIR / f"{VERSION}/items.json").read_bytes())
    rune_icons = dict_adapter.validate_json((OUTPUTS_DIR / f"{VERSION}/runes.json").read_bytes())

    output_path = OUTPUTS_DIR / "builds.md"
    output_path.write_text(
        tabulate(
            [
                [
                    to_markdown_image(c, champion_icons[c]),
                    " ".join(to_markdown_image(it, item_icons[it]) for it in items),
                    " ".join(to_markdown_image(r, rune_icons[r]) for r in runes),
                ]
                for c, (items, runes) in BUILDS.items()
            ],
            tablefmt="github",
            headers=["Champion", "Items", "Runes"],
        )
    )
    print(output_path)
