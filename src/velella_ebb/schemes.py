"""Version orderings ported from the Ebb TypeScript reference (``src/vers/``)."""

import re
from functools import cmp_to_key

_MAX_LENGTH = 256


def _cmp(left, right) -> int:
    return (left > right) - (left < right)


def _checked(pattern: re.Pattern, version: str, name: str) -> re.Match:
    match = pattern.fullmatch(version) if len(version) <= _MAX_LENGTH else None
    if not match:
        raise ValueError(f"invalid {name} version: {version!r}")
    return match


# intdot: dot-separated integers; anything after the first other character is ignored.
_INTDOT = re.compile(r"([0-9][0-9.]*).*", re.DOTALL)


def intdot_key(version: str) -> tuple:
    parts = [int(n) for n in _checked(_INTDOT, version, "intdot")[1].split(".") if n]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def lexicographic_key(version: str) -> str:
    return version


# Gem::Version#<=> (RubyGems 3).
_GEM = re.compile(r"[0-9]+(?:\.[0-9a-zA-Z]+)*(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def _gem_segments(version: str) -> list:
    _checked(_GEM, version, "RubyGems")
    parts = re.findall(r"[0-9]+|[A-Za-z]+", version.replace("-", ".pre."))
    return [int(part) if part.isdigit() else part for part in parts]


def _gem_canonical(parts: list) -> list:
    split = next((i for i, part in enumerate(parts) if isinstance(part, str)), len(parts))

    def trim(items: list) -> list:
        while items and items[-1] == 0:
            items.pop()
        return items

    return trim(parts[:split]) + trim(parts[split:])


def _gem_compare(left: list, right: list) -> int:
    if _gem_canonical(left) == _gem_canonical(right):
        return 0
    for index in range(max(len(left), len(right))):
        x = left[index] if index < len(left) else 0
        y = right[index] if index < len(right) else 0
        if x == y:
            continue
        if isinstance(x, str) != isinstance(y, str):
            return -1 if isinstance(x, str) else 1
        return _cmp(x, y)
    return 0


_gem_order = cmp_to_key(_gem_compare)


def gem_key(version: str):
    return _gem_order(_gem_segments(version))


# NuGet: four numeric parts, SemVer 2.0 prerelease rules, case-insensitive labels.
_NUGET = re.compile(
    r"v?([0-9]+)(?:\.([0-9]+))?(?:\.([0-9]+))?(?:\.([0-9]+))?"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)


def nuget_key(version: str) -> tuple:
    match = _checked(_NUGET, version, "NuGet")
    release = tuple(
        (0, int(part), "") if part.isdigit() else (1, 0, part.lower())
        for part in (match[5].split(".") if match[5] else ())
    )
    return tuple(int(match[i] or 0) for i in range(1, 5)), not release, release


# Maven 3.9 ComparableVersion. An item is an int, a str qualifier, a
# (str, int) combination or a _List.
_QUALIFIERS = ["alpha", "beta", "milestone", "rc", "snapshot", "", "sp"]
_ALIASES = {"ga": "", "final": "", "release": "", "cr": "rc"}
_RELEASE = str(_QUALIFIERS.index(""))


class _List(list):
    def __init__(self, from_trailing_dot: bool = False):
        super().__init__()
        self.from_trailing_dot = from_trailing_dot


def _qualifier(value: str, followed_by_digit: bool = False) -> str:
    if followed_by_digit and len(value) == 1:
        value = {"a": "alpha", "b": "beta", "m": "milestone"}.get(value, value)
    return _ALIASES.get(value, value)


def _comparable(qualifier: str) -> str:
    if qualifier in _QUALIFIERS:
        return str(_QUALIFIERS.index(qualifier))
    return f"{len(_QUALIFIERS)}-{qualifier}"


def _is_null(item) -> bool:
    if isinstance(item, int):
        return item == 0
    if isinstance(item, str):
        return _comparable(item) == _RELEASE
    return isinstance(item, _List) and not item


def _item_compare(left, right) -> int:
    if isinstance(left, int):
        if right is None:
            return 0 if left == 0 else 1
        return _cmp(left, right) if isinstance(right, int) else 1
    if isinstance(left, str):
        if right is None:
            return _cmp(_comparable(left), _RELEASE)
        if isinstance(right, str):
            return _cmp(_comparable(left), _comparable(right))
        if isinstance(right, tuple):
            return _item_compare(left, right[0]) or -1
        return -1
    if isinstance(left, tuple):
        if right is None:
            return _item_compare(left[0], None)
        if isinstance(right, str):
            return _item_compare(left[0], right) or 1
        if isinstance(right, tuple):
            return _item_compare(left[0], right[0]) or _cmp(left[1], right[1])
        return -1
    if right is None:
        return next((r for item in left if (r := _item_compare(item, None))), 0)
    if isinstance(right, int):
        return -1
    if not isinstance(right, _List):
        return 1
    for index in range(max(len(left), len(right))):
        x = left[index] if index < len(left) else None
        y = right[index] if index < len(right) else None
        result = -_item_compare(y, x) if x is None else _item_compare(x, y)
        if result:
            return result
    return 0


def _normalize(items: _List) -> None:
    for index in range(len(items) - 1, -1, -1):
        if not _is_null(items[index]):
            continue
        following = items[index + 1] if index + 1 < len(items) else None
        if index == len(items) - 1 or isinstance(following, str):
            del items[index]
        elif (
            isinstance(following, _List)
            and not following.from_trailing_dot
            and following
            and isinstance(following[0], (str, tuple))
        ):
            del items[index]


def _item(combination: bool, digit: bool, text: str):
    if combination:
        text = text.replace("-", "")
        at = next(i for i, char in enumerate(text) if char.isdigit())
        return _qualifier(text[:at], True), int(text[at:])
    return int(text) if digit else _qualifier(text)


def _maven_parse(version: str) -> _List:
    text = version.lower()
    root = current = _List()
    stack = [root]
    digit = combination = False
    start = 0

    def push(from_trailing_dot: bool = False) -> None:
        nonlocal current
        following = _List(from_trailing_dot)
        current.append(following)
        current = following
        stack.append(following)

    for index, char in enumerate(text):
        if char == ".":
            current.append(0 if index == start else _item(combination, digit, text[start:index]))
            combination = False
            start = index + 1
        elif char == "-":
            if index == start:
                current.append(0)
            elif not digit and text[index + 1 : index + 2].isdigit():
                combination = True
                continue
            else:
                current.append(_item(combination, digit, text[start:index]))
            start = index + 1
            if current:
                push()
            combination = False
        elif "0" <= char <= "9":
            if not digit and index > start:
                combination = True
                if current:
                    push()
            digit = True
        else:
            if digit and index > start:
                current.append(_item(combination, True, text[start:index]))
                start = index
                push()
                combination = False
            digit = False

    if len(text) > start:
        if not digit and current:
            push(start > 0 and text[start - 1] == ".")
        current.append(_item(combination, digit, text[start:]))
    for items in reversed(stack):
        _normalize(items)
    return root


_MAVEN = re.compile(r"[!-~]+")
_maven_order = cmp_to_key(_item_compare)


def maven_key(version: str):
    _checked(_MAVEN, version, "Maven")
    return _maven_order(_maven_parse(version))


# dpkg's comparison (deb-version(7)): [epoch:]upstream[-revision].
_DEB = re.compile(r"(?:([0-9]+):)?([0-9][A-Za-z0-9.+~:-]*?)(?:-([A-Za-z0-9.+~]+))?")


def _deb_order(char: str) -> int:
    if not char or char.isdigit():
        return 0
    if char == "~":
        return -1
    return ord(char) if char.isalpha() else ord(char) + 256


def _deb_fragment(left: str, right: str) -> int:
    pattern = re.compile(r"([^0-9]*)([0-9]*)")
    while left or right:
        a, b = pattern.match(left), pattern.match(right)
        for index in range(max(len(a[1]), len(b[1]))):
            result = _cmp(_deb_order(a[1][index : index + 1]), _deb_order(b[1][index : index + 1]))
            if result:
                return result
        result = _cmp(int(a[2] or 0), int(b[2] or 0))
        if result:
            return result
        left, right = left[a.end() :], right[b.end() :]
    return 0


def _deb_compare(a: tuple, b: tuple) -> int:
    return _cmp(a[0], b[0]) or _deb_fragment(a[1], b[1]) or _deb_fragment(a[2], b[2])


_deb_key_order = cmp_to_key(_deb_compare)


def deb_key(version: str):
    match = _checked(_DEB, version, "Debian")
    if ":" in match[2] and match[1] is None:
        raise ValueError(f"invalid Debian version: {version!r}")
    return _deb_key_order((int(match[1] or 0), match[2], match[3] or ""))


# rpmvercmp() with epoch handling: [epoch:]version[-release].
_RPM = re.compile(r"(?:([0-9]+):)?([A-Za-z0-9._+~^]+?)(?:-([A-Za-z0-9._+~^]+))?")


def _rpm_vercmp(left: str, right: str) -> int:
    if left == right:
        return 0
    token = re.compile(r"[^A-Za-z0-9~^]*([0-9]+|[A-Za-z]+|~|\^)?")
    i = j = 0
    while i < len(left) or j < len(right):
        a, b = token.match(left, i), token.match(right, j)
        x, y = a[1] or "", b[1] or ""
        # "~" sorts before everything, including the end of the string.
        if x == "~" or y == "~":
            if x != "~":
                return 1
            if y != "~":
                return -1
        # "^" sorts after the end of the string but before any other segment.
        elif x == "^" or y == "^":
            if not x:
                return -1
            if not y:
                return 1
            if x != "^":
                return 1
            if y != "^":
                return -1
        elif not x or not y:
            return _cmp(bool(x), bool(y))
        elif x.isdigit() != y.isdigit():
            return 1 if x.isdigit() else -1
        else:
            result = _cmp(int(x), int(y)) if x.isdigit() else _cmp(x, y)
            if result:
                return result
        i, j = a.end(), b.end()
    return 0


def _rpm_compare(a: tuple, b: tuple) -> int:
    return _cmp(a[0], b[0]) or _rpm_vercmp(a[1], b[1]) or _rpm_vercmp(a[2], b[2])


_rpm_key_order = cmp_to_key(_rpm_compare)


def rpm_key(version: str):
    match = _checked(_RPM, version, "RPM")
    return _rpm_key_order((int(match[1] or 0), match[2], match[3] or ""))


# apk-tools (src/version.c): digits[.digits...][letter][_suffix[n]...][-rN].
_APK = re.compile(
    r"([0-9]+(?:\.[0-9]+)*)([a-z]?)"
    r"((?:_(?:alpha|beta|pre|rc|cvs|svn|git|hg|p)[0-9]*)*)(?:-r([0-9]+))?"
)
_APK_SUFFIX = {
    "alpha": -4,
    "beta": -3,
    "pre": -2,
    "rc": -1,
    "cvs": 0,
    "svn": 1,
    "git": 2,
    "hg": 3,
    "p": 4,
}


def apk_key(version: str) -> tuple:
    match = _checked(_APK, version, "Alpine")
    first, *rest = match[1].split(".")
    # A component with a leading zero sorts by how many zeros it has.
    numbers = [(1, int(first))] + [
        (0, -(len(part) - len(part.lstrip("0"))), int(part)) if part[0] == "0" else (1, int(part))
        for part in rest
    ]
    suffixes = [
        (_APK_SUFFIX[name], int(number or 0))
        for name, number in re.findall(r"_([a-z]+)([0-9]*)", match[3])
    ]
    # The terminator sorts after pre-release suffixes and before post-release ones.
    return tuple(numbers), match[2], (*suffixes, (-0.5, 0)), int(match[4] or 0)
