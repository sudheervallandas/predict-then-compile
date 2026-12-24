"""Policy text parsing without silently replacing repeated mapping keys."""
from __future__ import annotations

import json
from typing import Any

import yaml
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode

_MERGE_KEY = object()


class DuplicatePolicyKey(ValueError):
    """A JSON policy mapping repeats a key."""


class _UniqueSafeLoader(yaml.SafeLoader):
    def construct_mapping(self, node: Any, deep: bool = False) -> dict[Any, Any]:
        if not isinstance(node, MappingNode):
            return super().construct_mapping(node, deep=deep)
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = (_MERGE_KEY if key_node.tag == "tag:yaml.org,2002:merge"
                   else self.construct_object(key_node, deep=deep))
            try:
                repeated = key in seen
                seen.add(key)
            except TypeError as exc:
                raise ConstructorError("while constructing a mapping", node.start_mark,
                                       "found unhashable key", key_node.start_mark) from exc
            if repeated:
                raise ConstructorError("while constructing a mapping", node.start_mark,
                                       f"found duplicate key {key_node.value!r}", key_node.start_mark)
        # Check explicit keys before SafeLoader expands << merges: an explicit
        # override of a merged default is intentional, not a repeated source key.
        return super().construct_mapping(node, deep=deep)


class _ObjectPairs(list[tuple[str, Any]]):
    """Keep JSON object pairs distinct from arrays until duplicates are checked."""


def _json_value(node: Any, location: str) -> Any:
    if isinstance(node, _ObjectPairs):
        result: dict[str, Any] = {}
        for key, value in node:
            if key in result:
                raise DuplicatePolicyKey(f"duplicate key {key!r} at {location}[{key!r}]")
            result[key] = _json_value(value, f"{location}[{key!r}]")
        return result
    if isinstance(node, list):
        return [_json_value(value, f"{location}[{index}]") for index, value in enumerate(node)]
    return node


def load_policy_text(text: str, *, json_format: bool = False, strict: bool = True) -> Any:
    """Load policy text, preserving legacy parser behavior when strict is false."""
    if json_format:
        if strict:
            return _json_value(json.loads(text, object_pairs_hook=_ObjectPairs), "$")
        return json.loads(text)
    return yaml.load(text, Loader=_UniqueSafeLoader) if strict else yaml.safe_load(text)
