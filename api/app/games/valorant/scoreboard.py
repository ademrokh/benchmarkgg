from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from functools import lru_cache
from io import BytesIO
from threading import Lock
from typing import Literal, Protocol

from PIL import Image, UnidentifiedImageError

from app.games.valorant.schemas import (
    ScoreboardConfirmation,
    ScoreboardExtractionResponse,
    ScoreboardPlayerRow,
)

ScoreboardFormat = Literal["ingame", "tracker_gg"]
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
TRACKED_NAME_MATCH_THRESHOLD = 0.88
TRACKED_NAME_MATCH_MARGIN = 0.05
AGENT_NAMES = (
    "Astra",
    "Breach",
    "Brimstone",
    "Chamber",
    "Clove",
    "Cypher",
    "Deadlock",
    "Fade",
    "Gekko",
    "Harbor",
    "Iso",
    "Jett",
    "KAY/O",
    "Killjoy",
    "Neon",
    "Omen",
    "Phoenix",
    "Raze",
    "Reyna",
    "Sage",
    "Skye",
    "Sova",
    "Tejo",
    "Viper",
    "Vyse",
    "Waylay",
    "Yoru",
)


class InvalidScoreboardImage(ValueError):
    """Raised when an uploaded screenshot is not a supported, safe image."""


class PaddleOCRUnavailable(RuntimeError):
    """Raised when local PaddleOCR dependencies are not installed."""


@dataclass(frozen=True)
class OCRWord:
    text: str
    left: float
    top: float
    right: float
    bottom: float

    @property
    def x(self) -> float:
        return (self.left + self.right) / 2

    @property
    def y(self) -> float:
        return (self.top + self.bottom) / 2


class OCRReader(Protocol):
    def recognize(self, image: Image.Image, source_format: ScoreboardFormat) -> list[OCRWord]: ...


def prepare_screenshot(image_bytes: bytes) -> Image.Image:
    if not image_bytes:
        raise InvalidScoreboardImage("Choose a screenshot to upload.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise InvalidScoreboardImage("Screenshot exceeds the 5 MB limit.")

    try:
        with Image.open(BytesIO(image_bytes)) as probe:
            if probe.format not in {"PNG", "JPEG", "WEBP"}:
                raise InvalidScoreboardImage("Only PNG, JPEG, and WebP screenshots are supported.")
            width, height = probe.size
            if width < 320 or height < 200:
                raise InvalidScoreboardImage("Screenshot dimensions are too small to read.")
            if width * height > MAX_IMAGE_PIXELS:
                raise InvalidScoreboardImage("Screenshot dimensions exceed the safe processing limit.")
            probe.verify()
        with Image.open(BytesIO(image_bytes)) as source:
            source.load()
            cleaned = BytesIO()
            source.convert("RGB").save(cleaned, format="PNG")
        cleaned.seek(0)
        with Image.open(cleaned) as sanitized:
            sanitized.load()
            return sanitized.copy()
    except InvalidScoreboardImage:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidScoreboardImage("The uploaded file is not a valid supported image.") from exc


class PaddleOCRReader:
    def __init__(self) -> None:
        self._engine = None
        self._lock = Lock()

    def recognize(self, image: Image.Image, source_format: ScoreboardFormat) -> list[OCRWord]:
        with self._lock:
            if self._engine is None:
                try:
                    from paddleocr import PaddleOCR
                except ImportError as exc:
                    raise PaddleOCRUnavailable(
                        "PaddleOCR is not installed. Install the API requirements using Python 3.11."
                    ) from exc
                self._engine = PaddleOCR(use_angle_cls=True, lang="en", show_log=False, use_gpu=False)

            words = self._recognize_image(image)
            if source_format == "tracker_gg":
                regions = (
                    (0.15, 0.30, 0.84, 0.94, 2),
                    (0.16, 0.095, 0.46, 0.18, 3),
                    (0.18, 0.095, 0.32, 0.17, 4),
                    (0.277, 0.102, 0.347, 0.156, 5),
                )
            else:
                regions = (
                    (0, 0.12, 0.19, 0.24, 3),
                    (0.86, 0.12, 1, 0.23, 3),
                )
            for left, top, right, bottom, scale in regions:
                box = (
                    int(image.width * left),
                    int(image.height * top),
                    int(image.width * right),
                    int(image.height * bottom),
                )
                crop = image.crop(box)
                enlarged = crop.resize((crop.width * scale, crop.height * scale))
                words = [
                    word
                    for word in words
                    if not (box[0] <= word.x <= box[2] and box[1] <= word.y <= box[3])
                ]
                words.extend(
                    OCRWord(
                        text=word.text,
                        left=box[0] + word.left / scale,
                        top=box[1] + word.top / scale,
                        right=box[0] + word.right / scale,
                        bottom=box[1] + word.bottom / scale,
                    )
                    for word in self._recognize_image(enlarged)
                )
            return words

    def _recognize_image(self, image: Image.Image) -> list[OCRWord]:
        import numpy

        pages = self._engine.ocr(numpy.asarray(image), cls=True) or []
        words: list[OCRWord] = []
        for page in pages:
            for item in page or []:
                box, recognition = item
                text = str(recognition[0]).strip()
                if not text:
                    continue
                points = [(float(point[0]), float(point[1])) for point in box]
                words.append(
                    OCRWord(
                        text=text,
                        left=min(point[0] for point in points),
                        top=min(point[1] for point in points),
                        right=max(point[0] for point in points),
                        bottom=max(point[1] for point in points),
                    )
                )
        return words

@lru_cache(maxsize=1)
def get_paddle_ocr_reader() -> OCRReader:
    return PaddleOCRReader()


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _compact(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _group_rows(words: list[OCRWord], image_height: int) -> list[list[OCRWord]]:
    rows: list[list[OCRWord]] = []
    tolerance = max(11, image_height * 0.02)
    for word in sorted(words, key=lambda item: (item.y, item.x)):
        row = next((candidate for candidate in rows if abs(candidate[0].y - word.y) <= tolerance), None)
        if row is None:
            rows.append([word])
        else:
            row.append(word)
    return [sorted(row, key=lambda item: item.x) for row in sorted(rows, key=lambda item: item[0].y)]


def _row_text(row: list[OCRWord]) -> str:
    return _clean_text(" ".join(word.text for word in row))


def _number(text: str) -> float | None:
    cleaned = text.replace(",", "").replace("%", "").replace("+", "").strip()
    cleaned = cleaned.replace("O", "0").replace("o", "0")
    if not re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
        return None
    return float(cleaned)


def _as_int(value: float | None) -> int | None:
    if value is None or not value.is_integer():
        return None
    return int(value)


def _row_int_near(row: list[OCRWord], anchor: float | None, image_width: int) -> int | None:
    if anchor is None:
        return None
    choices = [
        (_as_int(_number(word.text)), abs(word.x - anchor))
        for word in row
        if abs(word.x - anchor) <= image_width * 0.035
    ]
    choices = [(value, distance) for value, distance in choices if value is not None]
    return min(choices, key=lambda item: item[1])[0] if choices else None


def _find_anchor(words: list[OCRWord], label: str, image_width: int) -> float | None:
    matches = [
        word.x
        for word in words
        if _compact(word.text) == label and 0.3 * image_width <= word.x <= 0.9 * image_width
    ]
    return min(matches) if matches else None


def _color_category(color: tuple[int, int, int]) -> str | None:
    red, green, blue = color
    if green - red >= 4 and blue - red >= 0:
        return "teal"
    if red - green >= 8:
        return "red"
    return None


def _team_row_color(image: Image.Image, y: float) -> str | None:
    colors = [
        _color_category(image.getpixel((int(image.width * fraction), int(y))))
        for fraction in (0.86, 0.89, 0.92)
    ]
    teal_count = colors.count("teal")
    red_count = colors.count("red")
    if teal_count > red_count:
        return "teal"
    if red_count > teal_count:
        return "red"
    return None


def _first_score_color(words: list[OCRWord], image: Image.Image) -> str | None:
    text = _compact(" ".join(word.text for word in words))
    if "victory" in text:
        return "teal"
    if "defeat" in text:
        return "red"

    score_word = next(
        (
            word
            for word in sorted(words, key=lambda item: (item.y, item.x))
            if word.x < image.width * 0.2
            and word.y < image.height * 0.25
            and re.fullmatch(r"\d{1,2}", word.text.strip())
        ),
        None,
    )
    if score_word is None:
        return None
    left = max(0, int(score_word.left))
    top = max(0, int(score_word.top))
    right = min(image.width, int(score_word.right))
    bottom = min(image.height, int(score_word.bottom))
    red_pixels = 0
    teal_pixels = 0
    for y in range(top, bottom):
        for x in range(left, right):
            red, green, blue = image.getpixel((x, y))
            if red > 80 and red > green * 1.2 and red > blue * 1.15:
                red_pixels += 1
            elif green > red * 1.2 and blue > red * 1.2 and green > 50:
                teal_pixels += 1
    if teal_pixels > red_pixels:
        return "teal"
    if red_pixels > teal_pixels:
        return "red"
    return None


def _team_round_score(row: list[OCRWord], team_label: str, image_width: int) -> int | None:
    for word in row:
        match = re.search(
            rf"\b(?:T)?eam\s*{team_label}\s*:?\s*(\d{{1,2}})\b",
            word.text,
            re.IGNORECASE,
        )
        if match:
            return int(match.group(1))

    label_x = next(
        (
            word.x
            for index, word in enumerate(row)
            if _compact(word.text) in {f"team{team_label.lower()}", f"eam{team_label.lower()}"}
            or (
                _compact(word.text) == "team"
                and index + 1 < len(row)
                and _compact(row[index + 1].text) == team_label.lower()
            )
        ),
        None,
    )
    if label_x is None:
        return None
    scores = [
        (abs(word.x - label_x), _as_int(_number(word.text)))
        for word in row
        if abs(word.x - label_x) <= image_width * 0.02
        and _as_int(_number(word.text)) is not None
    ]
    return int(min(scores, key=lambda item: item[0])[1]) if scores else None


def _name_in_row(
    row: list[OCRWord],
    *,
    image_width: int,
    right_edge: float,
) -> str:
    agent_tokens = {_compact(agent) for agent in AGENT_NAMES}
    rank_pattern = re.compile(
        r"o?(?:iron|bronze|silver|gold|platinum|diamond|ascendant|immortal|radiant)(?:[1-3]|i{1,3})?"
    )
    candidates = [
        word.text.strip()
        for word in row
        if 0.12 * image_width <= word.x < right_edge
        and any(character.isalpha() for character in word.text)
        and _compact(word.text) not in agent_tokens
        and not rank_pattern.fullmatch(_compact(word.text).strip("!.,"))
        and _compact(word.text) not in {
            "teama",
            "teamb",
            "currentrank",
            "avgrank",
            "scoreboard",
            "performance",
        }
    ]
    return _clean_text(" ".join(candidates))[:80]


def _parse_ingame_rows(
    words: list[OCRWord],
    rows: list[list[OCRWord]],
    image: Image.Image,
) -> list[ScoreboardPlayerRow]:
    image_width = image.width
    kda_anchor = _find_anchor(words, "kda", image_width)
    score_anchor = _find_anchor(words, "performancescore", image_width)
    if score_anchor is None:
        score_anchor = _find_anchor(words, "score", image_width)
    if kda_anchor is None:
        return []

    result: list[tuple[float, ScoreboardPlayerRow]] = []
    for row in rows:
        kda_word = next(
            (
                word
                for word in row
                if re.search(r"\d+\s*[/|]\s*\d+\s*[/|]\s*\d+", word.text)
                and abs(word.x - kda_anchor) <= image_width * 0.07
            ),
            None,
        )
        if kda_word is None:
            continue
        parsed_kda = re.search(r"(\d+)\s*[/|]\s*(\d+)\s*[/|]\s*(\d+)", kda_word.text)
        if parsed_kda is None:
            continue
        edge = score_anchor or kda_anchor
        name = _name_in_row(row, image_width=image_width, right_edge=edge - image_width * 0.02)
        if not name:
            continue
        agent = next(
            (
                agent_name
                for agent_name in AGENT_NAMES
                if any(_compact(word.text) == _compact(agent_name) for word in row)
            ),
            None,
        )
        score = None
        if score_anchor is not None:
            score_candidates = [
                (_number(word.text), abs(word.x - score_anchor))
                for word in row
                if abs(word.x - score_anchor) <= image_width * 0.035
            ]
            score_candidates = [(value, distance) for value, distance in score_candidates if value is not None]
            if score_candidates:
                score = min(score_candidates, key=lambda item: item[1])[0]
        first_blood_anchor = _find_anchor(words, "firstbloods", image_width)
        plants_anchor = _find_anchor(words, "plants", image_width)
        defuses_anchor = _find_anchor(words, "defuses", image_width)

        result.append(
            (
                kda_word.y,
                ScoreboardPlayerRow(
                    player_name=name,
                    team="team_a",
                    agent=agent,
                    performance_score=score,
                    kills=int(parsed_kda.group(1)),
                    deaths=int(parsed_kda.group(2)),
                    assists=int(parsed_kda.group(3)),
                    first_kills=_row_int_near(row, first_blood_anchor, image_width),
                    plants=_row_int_near(row, plants_anchor, image_width),
                    defuses=_row_int_near(row, defuses_anchor, image_width),
                ),
            )
        )

    result.sort(key=lambda item: item[0])
    first_team_color = _first_score_color(words, image)
    row_colors = [_team_row_color(image, y) for y, _ in result]
    if first_team_color is None or not any(row_colors):
        return _assign_teams([player for _, player in result])
    return [
        player.model_copy(
            update={
                "team": (
                    "team_a"
                    if row_color == first_team_color
                    else "team_b"
                    if row_color is not None
                    else "team_a"
                    if index < 5
                    else "team_b"
                )
            }
        )
        for index, ((_, player), row_color) in enumerate(zip(result, row_colors))
    ]


def _parse_tracker_rows(
    words: list[OCRWord],
    rows: list[list[OCRWord]],
    image_width: int,
) -> list[ScoreboardPlayerRow]:
    anchors: dict[str, float] = {}
    for label in ("acs", "k", "d", "a", "adr", "hs", "kast", "fk", "fd", "mk"):
        anchor = _find_anchor(words, label, image_width)
        if anchor is not None:
            anchors[label] = anchor
    if "acs" not in anchors:
        return []
    if not all(key in anchors for key in ("k", "d", "a")):
        if "adr" not in anchors or anchors["adr"] <= anchors["acs"]:
            return []
        column_width = (anchors["adr"] - anchors["acs"]) / 7
        for index, label in enumerate(("k", "d", "a"), start=1):
            anchors.setdefault(label, anchors["acs"] + column_width * index)

    result: list[tuple[float, ScoreboardPlayerRow]] = []
    for row in rows:
        name = _name_in_row(
            row,
            image_width=image_width,
            right_edge=anchors["acs"] - image_width * 0.02,
        )

        values: dict[str, float] = {}
        for label, anchor in anchors.items():
            candidates = [
                (value, abs(word.x - anchor))
                for word in row
                if abs(word.x - anchor) <= image_width * 0.025
                and (value := _number(word.text)) is not None
            ]
            if candidates:
                values[label] = min(candidates, key=lambda item: item[1])[0]
        core = [_as_int(values.get(label)) for label in ("k", "d", "a")]
        acs = values.get("acs")
        if acs is None:
            continue
        player = ScoreboardPlayerRow(
            player_name=name,
            team="team_a",
            acs=acs,
            kills=core[0],
            deaths=core[1],
            assists=core[2],
            adr=values.get("adr"),
            headshot_pct=values.get("hs"),
            kast_pct=values.get("kast"),
            first_kills=_as_int(values.get("fk")),
            first_deaths=_as_int(values.get("fd")),
            multi_kills=_as_int(values.get("mk")),
        )
        result.append((row[0].y, player))

    result.sort(key=lambda item: item[0])
    return _assign_teams([player for _, player in result])


def _assign_teams(players: list[ScoreboardPlayerRow]) -> list[ScoreboardPlayerRow]:
    split = 5 if len(players) >= 10 else (len(players) + 1) // 2
    return [
        player.model_copy(update={"team": "team_a" if index < split else "team_b"})
        for index, player in enumerate(players)
    ]


def _match_metadata(
    rows: list[list[OCRWord]],
    image_width: int,
) -> tuple[str | None, str | None, datetime | None, int | None, int | None]:
    text = " ".join(_row_text(row) for row in rows)
    compact_text = _clean_text(text)

    map_names = (
        "Abyss",
        "Ascent",
        "Bind",
        "Breeze",
        "Corrode",
        "Fracture",
        "Haven",
        "Icebox",
        "Lotus",
        "Pearl",
        "Split",
        "Sunset",
        "Summit",
    )
    map_name = next(
        (name for name in map_names if re.search(rf"\b{re.escape(name)}\b", compact_text, re.IGNORECASE)),
        None,
    )
    queue_tokens = {
        "UNRATED": "unrated",
        "NORMAL": "unrated",
        "COMPETITIVE": "competitive",
        "RANKED": "competitive",
        "DEATHMATCH": "deathmatch",
        "SWIFTPLAY": "swiftplay",
        "SPIKERUSH": "spike_rush",
    }
    compact_upper = _compact(compact_text).upper()
    queue = next(
        (value for label, value in queue_tokens.items() if label in compact_upper),
        None,
    )
    rounds_a = rounds_b = None
    result_match = re.search(r"\b(\d{1,2})\s*(?:DEFEAT|VICTORY|DRAW)\s*(\d{1,2})\b", compact_text, re.IGNORECASE)
    if result_match:
        rounds_a, rounds_b = int(result_match.group(1)), int(result_match.group(2))
    else:
        for row in rows:
            row_text = _row_text(row)
            compact_row = _compact(row_text)
            if "teama" in compact_row and "teamb" in compact_row:
                score_pair = next(
                    (
                        re.fullmatch(r"\s*(\d{1,2})\s*[:|]\s*(\d{1,2})\s*", word.text)
                        for word in row
                        if re.fullmatch(r"\s*\d{1,2}\s*[:|]\s*\d{1,2}\s*", word.text)
                    ),
                    None,
                )
                if score_pair:
                    rounds_a, rounds_b = int(score_pair.group(1)), int(score_pair.group(2))
            if "teama" in compact_row:
                score = _team_round_score(row, "A", image_width)
                if score is not None:
                    rounds_a = score
            if "teamb" in compact_row or "eamb" in compact_row:
                score = _team_round_score(row, "B", image_width)
                if score is not None:
                    rounds_b = score

    played_at = None
    date_time = re.search(
        r"\b(\d{1,2}/\d{1,2}/\d{2,4})[,.]?\s*(\d{1,2}:\d{2}\s*[AP]M)\b",
        compact_text,
        re.IGNORECASE,
    )
    if date_time:
        time_text = re.sub(r"\s*([AP]M)$", r" \1", date_time.group(2).upper())
        for date_format in ("%m/%d/%y %I:%M %p", "%m/%d/%Y %I:%M %p"):
            try:
                played_at = datetime.strptime(
                    f"{date_time.group(1)} {time_text}",
                    date_format,
                )
                break
            except ValueError:
                continue
    if played_at is None:
        long_date = re.search(
            r"\b([A-Z]{3})\s*(\d{1,2})[,.\s]*(\d{4})\b",
            compact_text,
            re.IGNORECASE,
        )
        if long_date:
            try:
                played_at = datetime.strptime(
                    f"{long_date.group(1).title()} {long_date.group(2)} {long_date.group(3)}",
                    "%b %d %Y",
                )
            except ValueError:
                played_at = None
    return map_name, queue, played_at, rounds_a, rounds_b


def scoreboard_validation_errors(data: ScoreboardConfirmation) -> list[str]:
    errors: list[str] = []
    if not data.map_name.strip():
        errors.append("map_name: map is required.")
    if not data.queue.strip():
        errors.append("queue: queue is required.")
    if data.played_at is None:
        errors.append("played_at: match date and time are required.")
    if len(data.players) != 10:
        errors.append("players: exactly 10 scoreboard rows are required.")
    team_a = [player for player in data.players if player.team == "team_a"]
    team_b = [player for player in data.players if player.team == "team_b"]
    if len(team_a) != 5:
        errors.append("players.team_a: exactly 5 players are required.")
    if len(team_b) != 5:
        errors.append("players.team_b: exactly 5 players are required.")
    for index, player in enumerate(data.players):
        if not player.player_name.strip():
            errors.append(f"players[{index}].player_name: player name is required.")
        for field_name in ("kills", "deaths", "assists"):
            if getattr(player, field_name) is None:
                errors.append(f"players[{index}].{field_name}: value is required.")
    if data.team_a_rounds is None:
        errors.append("team_a_rounds: score is required.")
    if data.team_b_rounds is None:
        errors.append("team_b_rounds: score is required.")
    if data.team_a_rounds is not None and data.team_b_rounds is not None:
        total_rounds = data.team_a_rounds + data.team_b_rounds
        if total_rounds < 1 or total_rounds > 50:
            errors.append("team_a_rounds/team_b_rounds: total round score must be between 1 and 50.")
    if len(data.players) == 10 and all(
        player.kills is not None and player.deaths is not None for player in data.players
    ):
        team_a_kills = sum(player.kills or 0 for player in team_a)
        team_b_kills = sum(player.kills or 0 for player in team_b)
        team_a_deaths = sum(player.deaths or 0 for player in team_a)
        team_b_deaths = sum(player.deaths or 0 for player in team_b)
        if team_a_kills != team_b_deaths:
            errors.append(
                "players.team_a.kills/team_b.deaths: totals differ "
                f"({team_a_kills} kills, {team_b_deaths} deaths)."
            )
        if team_b_kills != team_a_deaths:
            errors.append(
                "players.team_b.kills/team_a.deaths: totals differ "
                f"({team_b_kills} kills, {team_a_deaths} deaths)."
            )
    if data.tracked_player_index is None or data.tracked_player_index >= len(data.players):
        errors.append("tracked_player_index: choose your row from the scoreboard.")
    return errors


def _normalize_player_match_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value).casefold()
    without_marks = "".join(character for character in decomposed if not unicodedata.combining(character))
    return " ".join(without_marks.split())


def _tracked_player_index(players: list[ScoreboardPlayerRow], account_identifier: str) -> int | None:
    account_name, separator, account_tag = account_identifier.partition("#")
    account_name = _normalize_player_match_text(account_name)
    account_tag = _normalize_player_match_text(account_tag) if separator else ""
    if not account_name:
        return None

    candidates: list[tuple[int, float, bool]] = []
    for index, player in enumerate(players):
        player_name, separator, player_tag = player.player_name.partition("#")
        player_name = _normalize_player_match_text(player_name)
        player_tag = _normalize_player_match_text(player_tag) if separator else ""
        if not player_name or (account_tag and player_tag and player_tag != account_tag):
            continue

        score = SequenceMatcher(None, account_name, player_name, autojunk=False).ratio()
        if score >= TRACKED_NAME_MATCH_THRESHOLD:
            candidates.append((index, score, bool(account_tag and player_tag == account_tag)))

    if not candidates:
        return None

    tagged_matches = [candidate for candidate in candidates if candidate[2]]
    if tagged_matches:
        candidates = tagged_matches

    exact_matches = [candidate for candidate in candidates if candidate[1] == 1]
    if len(exact_matches) == 1:
        return exact_matches[0][0]
    if len(exact_matches) > 1:
        return None

    candidates.sort(key=lambda candidate: candidate[1], reverse=True)
    if len(candidates) > 1 and candidates[0][1] - candidates[1][1] < TRACKED_NAME_MATCH_MARGIN:
        return None
    return candidates[0][0]


def extract_scoreboard(
    image: Image.Image,
    source_format: ScoreboardFormat,
    reader: OCRReader,
    account_name: str,
) -> ScoreboardExtractionResponse:
    words = reader.recognize(image, source_format)
    rows = _group_rows(words, image.height)
    if source_format == "ingame":
        players = _parse_ingame_rows(words, rows, image)
    else:
        players = _parse_tracker_rows(words, rows, image.width)
    overflow = len(players) > 20
    players = players[:20]

    map_name, queue, played_at, rounds_a, rounds_b = _match_metadata(rows, image.width)
    tracked_index = _tracked_player_index(players, account_name)

    draft = ScoreboardExtractionResponse(
        source_format=source_format,
        map_name=map_name,
        queue=queue,
        played_at=played_at,
        team_a_rounds=rounds_a,
        team_b_rounds=rounds_b,
        tracked_player_index=tracked_index,
        players=players,
    )
    confirmation = ScoreboardConfirmation(
        source_format=source_format,
        map_name=map_name or "",
        queue=queue or "",
        played_at=played_at,
        team_a_rounds=rounds_a,
        team_b_rounds=rounds_b,
        tracked_player_index=tracked_index,
        players=players,
    )
    errors = scoreboard_validation_errors(confirmation)
    if overflow:
        errors.append("players: OCR found more than 20 rows; remove extra detected rows before confirming.")
    if map_name is None:
        errors.append("map_name: map could not be read; enter it manually.")
    if queue is None:
        errors.append("queue: queue could not be read; enter it manually.")
    if played_at is None:
        errors.append("played_at: date and time could not be read; enter them manually.")
    draft.validation_errors = errors
    return draft
