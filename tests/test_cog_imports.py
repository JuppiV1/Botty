import importlib
import pkgutil

import bottyrpg.cogs


def test_every_cog_module_imports():
    modules = sorted(
        item.name
        for item in pkgutil.walk_packages(bottyrpg.cogs.__path__, prefix="bottyrpg.cogs.")
    )
    assert modules
    for module_name in modules:
        importlib.import_module(module_name)
