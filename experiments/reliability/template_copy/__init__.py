"""One verified template per version, and a private copy of it for every isolated job."""

from experiments.reliability.template_copy.optimized import TemplateStore

__all__ = ["TemplateStore"]
