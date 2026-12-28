"""目录质量以吨显示，保留比千克更精细的输入。"""

from decimal import Decimal

from django import template

from core.constants import FUEL_UNIT_MASS

register = template.Library()


@register.filter
def tonnes(value):
    if value is None:
        return "—"
    mass = Decimal(str(value))
    places = max(3, -mass.normalize().as_tuple().exponent)
    return f"{mass:.{places}f}"


@register.filter
def fuel_mass(capacity):
    """单罐满载的燃料质量，不含罐体干重。"""
    return Decimal(str(capacity)) * Decimal(str(FUEL_UNIT_MASS))
