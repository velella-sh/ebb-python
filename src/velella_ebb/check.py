"""Evaluate package lifecycle rules from caller-supplied evidence."""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from .purl import Purl, parse_purl, purl_identity
from .vers import (
    InvalidVersion,
    UnsupportedScheme,
    before_lower_bound,
    holds_every_version,
    vers_contains,
)

EVENTS = (
    "end-of-life",
    "removed",
    "end-of-support",
    "deprecated",
    "scheduled-end-of-life",
    "end-of-active-support",
    "end-of-extended-support",
)
Rule = Mapping[str, Any]
Verdict = Literal[
    "ok", "deprecated", "unsupported", "end-of-life", "removed", "scheduled", "no-data"
]
_VERDICTS = {
    "end-of-life": "end-of-life",
    "removed": "removed",
    "end-of-support": "unsupported",
    "deprecated": "deprecated",
    "scheduled-end-of-life": "scheduled",
    "end-of-active-support": "scheduled",
    "end-of-extended-support": "scheduled",
}
_FINISHED = {"end-of-life", "end-of-support", "removed", "end-of-extended-support"}
Status = Literal["affected", "no-match", "unknown", "invalid-version"]
# What a vendor says about lines with no end date, as in the TypeScript library
# (velella-sh/ebb, decision 0015): component to (listed VERS range, source page).
_SUPPORT_STATEMENTS: dict[str, tuple[str | None, str]] = {
    "pkg:generic/ghc": (
        "vers:semver/>=9.6.0|<9.15.0-0",
        "https://gitlab.haskell.org/ghc/ghc/-/wikis/GHC-Status",
    ),
    "pkg:chocolatey/unity": (
        "vers:intdot/>=6000.3|<6000.4",
        "https://unity.com/releases/unity-6/support",
    ),
    "pkg:generic/unreal-engine": (
        None,
        "https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-releases",
    ),
    "pkg:generic/r": (
        None,
        "https://developer.r-project.org/",
    ),
    "pkg:generic/zig": (
        None,
        "https://ziglang.org/download/",
    ),
    "pkg:github/julialang/julia": (
        "vers:semver/>=1.10.0|<1.11.0-0|>=1.13.0|<1.14.0-0",
        "https://julialang.org/downloads/support/",
    ),
    "pkg:github/wordpress/wordpress-develop": (
        "vers:semver/>=7.2.0|<7.3.0-0",
        "https://wordpress.org/documentation/article/supported-versions/",
    ),
    "pkg:composer/magento/product-community-edition": (
        None,
        "https://www.adobe.com/content/dam/cc/en/legal/terms/enterprise/pdfs/Adobe-Commerce-Software-Lifecycle-Policy.pdf",
    ),
    "pkg:github/magento/magento2": (
        None,
        "https://www.adobe.com/content/dam/cc/en/legal/terms/enterprise/pdfs/Adobe-Commerce-Software-Lifecycle-Policy.pdf",
    ),
}
_STATEMENTS_READ = "2026-12-29"
VERSION_LINE = re.compile(r"^v?(?:0+!)?([0-9]+)(?:\.([0-9]+))?", re.IGNORECASE)


def calendar_day(value: str) -> date:
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError(f"expected a UTC calendar day, got {value!r}")
    return result


def _normalize_rule(rule: Rule, purl: Purl) -> Rule:
    """Keep the supplied document intact while resolving optional rule metadata."""
    result = dict(rule)
    if "releaseLineDeadlines" not in rule and "x-release-line-deadlines" in rule:
        result["releaseLineDeadlines"] = rule["x-release-line-deadlines"]
    for field, extension, key in (
        ("estimated", "x-ruby", "estimated"),
        ("usageScope", "x-usage", "scope"),
        ("calendarSequence", "x-ical", "sequence"),
    ):
        hint = rule.get(extension)
        if field not in rule and isinstance(hint, Mapping) and key in hint:
            result[field] = hint[key]
    if "endOfLifeMonth" not in rule:
        for key, hint in rule.items():
            if key.startswith("x-") and isinstance(hint, Mapping):
                month = hint.get("endOfLifeMonth")
                if isinstance(month, str) and re.fullmatch(
                    r"[0-9]{4}-(0[1-9]|1[0-2])", month
                ):
                    result["endOfLifeMonth"] = month
                    break

    name = f"{purl.namespace}/{purl.name}" if purl.namespace else purl.name
    if purl.type in {"npm", "pub"}:
        result["package"] = name
    elif purl.type == "github" and rule.get("ecosystem") == "github-actions":
        result["action"] = name
    return result


def _with_release_line_deadline(rule: Rule, version: str) -> Rule:
    deadlines = rule.get("releaseLineDeadlines")
    if not isinstance(deadlines, Mapping):
        return rule
    result = dict(rule)
    result.pop("deadline", None)
    line = VERSION_LINE.match(version.strip())
    if line:
        major = line[1].lstrip("0") or "0"
        minor = (line[2].lstrip("0") or "0") if line[2] is not None else None
        deadline = deadlines.get(f"{major}.{minor}", deadlines.get(major))
        if isinstance(deadline, str):
            calendar_day(deadline)
            result["deadline"] = deadline
    return result


def _verdict(event: str, matched: list[Rule], day: str | None) -> Verdict:
    """Apply the extended-support adjustment to the most serious event."""
    verdict = _VERDICTS[event]
    until = next(
        (
            rule.get("deadline")
            for rule in matched
            if rule["event"] == "end-of-extended-support"
        ),
        None,
    )
    if until:
        if day is not None and day >= until:
            return "end-of-life"
        if verdict == "end-of-life":
            return "unsupported"
    return verdict


def _before_oldest_line(rules: list[Rule], version: str) -> bool:
    """True when the version predates every finished release line."""
    finished = [rule for rule in rules if rule["event"] in _FINISHED]
    return bool(finished) and all(
        before_lower_bound(rule["vers"], _rule_version(rule["vers"], version))
        for rule in finished
    )


def _is_component_rule(rule: Rule) -> bool:
    """Whether a rule can decide the component's own verdict."""
    if rule.get("usageScope") == "source":
        return False
    if "usage" not in rule:
        return True
    if any(item.get("kind") in {"call", "import", "config-key"} for item in rule["usage"]):
        return True
    symbol = re.fullmatch(
        r"pkg:generic/browser-extension/(?:chrome|edge|firefox)/symbol/([^/]+)", rule["purl"]
    )
    return bool(symbol and rule["usage"]) and all(
        item.get("kind") == "symbol"
        and not item.get("module")
        and item.get("symbol") == symbol[1]
        for item in rule["usage"]
    )


def _rule_version(expression: str, version: str) -> str:
    """Drop a leading ``v`` and build metadata where the scheme ignores them."""
    scheme = expression.removeprefix("vers:").split("/", 1)[0]
    if scheme in {"pypi", "deb", "rpm", "apk", "lexicographic"}:
        return version
    version = re.sub(r"^[vV]", "", version.strip())
    return version if scheme == "maven" else version.split("+", 1)[0]


@dataclass(frozen=True)
class Result:
    status: Status
    event: str | None = None
    deadline: str | None = None
    matched_rules: tuple[Rule, ...] = ()
    prediction: Rule | None = None
    matched_via: Literal["alias"] | None = None
    #: The status word shared with the Ebb TypeScript package and static API.
    #: ``None`` when the version is invalid. ``status`` is deprecated.
    verdict: Verdict | None = None
    #: Why ``verdict`` is ``no-data`` for a component Ebb records.
    reason: Literal["before-oldest-line", "support-not-stated"] | None = None
    #: ``url`` and ``accessedAt`` of the vendor support statement, when one was read.
    support_statement: Mapping[str, str] | None = None


class Reader:
    """Index a registry or bundle's rules for offline lookup."""

    def __init__(
        self,
        rules: Iterable[Rule],
        *,
        aliases: Mapping[str, str] | None = None,
        predictions: Iterable[Rule] = (),
    ) -> None:
        self._aliases = {
            purl_identity(key): purl_identity(value)
            for key, value in (aliases or {}).items()
        }
        self._index: dict[str, list[Rule]] = defaultdict(list)
        for rule in rules:
            purl = parse_purl(rule["purl"])
            identity = purl.identity
            self._index[self._aliases.get(identity, identity)].append(
                _normalize_rule(rule, purl)
            )
        self._predictions: dict[str, list[Rule]] = defaultdict(list)
        for prediction in predictions:
            identity = purl_identity(prediction["purl"])
            self._predictions[self._aliases.get(identity, identity)].append(prediction)

    def check(
        self,
        purl: str,
        version: str,
        as_of: str | date | None = None,
        *,
        historical: bool = True,
    ) -> Result:
        """Check evidence, projecting history only when an as-of day is supplied."""
        day = as_of.isoformat() if isinstance(as_of, date) else as_of
        if day is not None:
            calendar_day(day)

        name = purl_identity(purl)
        identity = self._aliases.get(name, name)
        candidates = [
            rule
            for rule in self._index.get(identity, ())
            if (
                day is None or not historical or rule["provenance"]["observedAt"] <= day
            )
            and rule.get("usage") != []
        ]
        components = [rule for rule in candidates if _is_component_rule(rule)]

        if self._aliases:
            direct = [
                rule for rule in candidates if purl_identity(rule["purl"]) == name
            ]
            if direct:
                components = [rule for rule in components if rule in direct]
            candidates = direct or candidates

        def effective_event(rule: Rule) -> str:
            event = rule["event"]
            deadline = rule.get("deadline")
            if (
                historical
                and day
                and event == "scheduled-end-of-life"
                and deadline
                and deadline <= day
            ):
                return "end-of-life"
            return event

        try:
            matched = [
                _with_release_line_deadline(rule, version)
                for rule in components
                if holds_every_version(rule["vers"])
                or vers_contains(rule["vers"], _rule_version(rule["vers"], version))
            ]
        except InvalidVersion:
            return Result("invalid-version")

        prediction = self._prediction(identity, version, matched)
        if not matched:
            verdict: Verdict = "ok" if components else "no-data"
            reason = statement = None
            if components and _before_oldest_line(components, version):
                verdict, reason = "no-data", "before-oldest-line"
            else:
                recorded = _SUPPORT_STATEMENTS.get(name)
                if not recorded and not any(
                    purl_identity(rule["purl"]) == name for rule in candidates
                ):
                    recorded = _SUPPORT_STATEMENTS.get(identity)
                if recorded:
                    listed, url = recorded
                    statement = {"url": url, "accessedAt": _STATEMENTS_READ}
                    try:
                        if not listed or not vers_contains(
                            listed, _rule_version(listed, version)
                        ):
                            verdict, reason = "no-data", "support-not-stated"
                    except InvalidVersion:
                        return Result("invalid-version")
            return Result(
                "no-match" if candidates else "unknown",
                prediction=prediction,
                verdict=verdict,
                reason=reason,
                support_statement=statement,
            )
        matched.sort(
            key=lambda rule: (
                min(
                    EVENTS.index(effective_event(rule)),
                    EVENTS.index("scheduled-end-of-life"),
                ),
                rule.get("deadline") or "9999-12-32",
            )
        )
        top = matched[0]
        return Result(
            "affected",
            effective_event(top),
            top.get("deadline"),
            tuple(matched),
            prediction,
            "alias" if purl_identity(top["purl"]) != name else None,
            _verdict(effective_event(top), matched, day),
        )

    def _prediction(self, purl: str, version: str, matched: list[Rule]) -> Rule | None:
        if any(
            rule["event"] in {"end-of-life", "scheduled-end-of-life"}
            and rule.get("deadline")
            and rule.get("confidence", "confirmed") == "confirmed"
            for rule in matched
        ):
            return None
        for prediction in self._predictions.get(purl, ()):
            try:
                matches = vers_contains(prediction["lineVers"], version)
            except (InvalidVersion, UnsupportedScheme):
                continue
            if matches:
                return {
                    "kind": "predicted",
                    **prediction["predictedEnd"],
                    "confidence": prediction["confidence"],
                }
        return None
