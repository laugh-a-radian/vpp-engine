"""适配器注册表（插件化扩展点）。"""

from typing import Dict, Type

from .base import BaseAdapter

_REGISTRY: Dict[str, Type[BaseAdapter]] = {}


def register(cls: Type[BaseAdapter]) -> Type[BaseAdapter]:
    """注册一个适配器类，以其 name 作为键。"""
    _REGISTRY[cls.name] = cls
    return cls


def get_adapter(name: str) -> Type[BaseAdapter]:
    if name not in _REGISTRY:
        raise KeyError(f"未注册适配器 '{name}'，可用: {list_adapters()}")
    return _REGISTRY[name]


def list_adapters():
    return sorted(_REGISTRY.keys())
