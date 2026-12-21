"""Package dependency graph helpers for stage 3.

These are pure functions over one deployment's running packages. They do no
I/O and never touch the store directly: callers pass in the ``requires_of``
and ``covered`` callables (normally ``Store.requires_of`` and
``Store.covered``).
"""
from __future__ import annotations


def via_map(running, requires_of):
    """Return ``{package_key: [top-level package names]}`` for one deployment.

    ``running`` maps ``(ecosystem, package)`` to the version text the
    deployment runs. An edge exists from P to Q when P's running release lists
    Q (in P's ecosystem) in ``requires`` and Q is in ``running``; the
    requirement does not need to hold. A package is top-level when no other
    running package has an edge to it.
    """
    keys = list(running)
    edges = {key: set() for key in keys}
    incoming = {key: set() for key in keys}
    for key in keys:
        ecosystem, _package = key
        for requirement in requires_of(ecosystem, key[1], running[key]) or []:
            target = (ecosystem, requirement["package"])
            if target == key or target not in running:
                continue
            if target not in edges[key]:
                edges[key].add(target)
                incoming[target].add(key)

    top_level = [key for key in keys if not incoming[key]]

    result = {key: set() for key in keys}
    for source in top_level:
        stack = [source]
        seen = set()
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            result[current].add(source[1])
            stack.extend(edges[current] - seen)
    return {key: sorted(names) for key, names in result.items()}


def requirements_hold(running_after, requires_of, covered, upgraded):
    """Check rule 3's requirement sentence for one deployment.

    Every requirement of a package that was upgraded, and every requirement on
    a package that was upgraded, must hold in the deployment's running set
    after all upgrades are carried out together. A requirement holds when the
    required package is running at a version inside its range.
    """
    upgraded = set(upgraded)
    for key, version in running_after.items():
        ecosystem = key[0]
        for requirement in requires_of(ecosystem, key[1], version) or []:
            target_key = (ecosystem, requirement["package"])
            if key not in upgraded and target_key not in upgraded:
                continue
            if target_key not in running_after:
                return False
            if not covered(ecosystem, running_after[target_key],
                           [requirement["range"]]):
                return False
    return True
