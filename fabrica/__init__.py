"""Inventario, órdenes y calidad para el caso académico de gabinetes."""

from .sistema import Fabrica, MaterialInsuficienteError, TransicionOrdenError

__all__ = ["Fabrica", "MaterialInsuficienteError", "TransicionOrdenError"]
