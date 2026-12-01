"""Pydantic data models shared by the checker, search, agent and UI.

Units: everything is in INCHES.
Coordinates: origin (0, 0) is the room's south-west corner.
  x grows to the east (room width), y grows to the north (room length).
  A placement's (x, y) is the south-west corner of the item AFTER rotation.
  rotation 90 or 270 swaps the item's width and depth.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Wall = Literal["north", "south", "east", "west"]


class Opening(BaseModel):
    kind: Literal["door", "window"]
    wall: Wall
    # Distance along the wall to the opening's near edge, measured from the
    # west end (north/south walls) or the south end (east/west walls).
    offset_in: float = Field(ge=0)
    width_in: float = Field(gt=0)
    sill_height_in: float = 0.0  # windows only


class Room(BaseModel):
    width_in: float = Field(gt=0, description="West-to-east size")
    length_in: float = Field(gt=0, description="South-to-north size")
    ceiling_in: float = Field(gt=0)
    openings: list[Opening] = []

    @property
    def doors(self) -> list[Opening]:
        return [o for o in self.openings if o.kind == "door"]

    @property
    def windows(self) -> list[Opening]:
        return [o for o in self.openings if o.kind == "window"]


class OwnedItem(BaseModel):
    """Furniture the user already has. Referenced in layouts as 'owned:<name>'."""
    name: str
    category: str
    width_in: float = Field(gt=0)
    depth_in: float = Field(gt=0)
    height_in: float = Field(gt=0)


class Product(BaseModel):
    id: str
    name: str
    category: str
    width_in: float
    depth_in: float
    height_in: float
    price: Optional[float] = None
    price_source: str = ""  # "synthetic" (estimated by our script) or "manual"
    style_tags: str = ""
    description: str = ""
    url: str = ""
    diagonal_in: Optional[float] = None  # TVs only
    dims_estimated: bool = False         # True if a dimension was filled with a default
    source: str = ""


class Placement(BaseModel):
    item_id: str  # catalog id like "SOFA-001" or "owned:<name>"
    x_in: float
    y_in: float
    rotation: int = 0


class DesignRequest(BaseModel):
    """Everything the UI collects before calling the agent."""
    room: Room
    owned: list[OwnedItem] = []
    wants: list[str] = []
    style: str = ""
    budget: float = 0.0  # 0 means no budget
    notes: str = ""


# --- Structured output of the agent -----------------------------------------
# No default values here on purpose: Gemini response schemas reject defaults.

class PlannedItem(BaseModel):
    item_id: str = Field(description="Catalog id, or 'owned:<name>' for owned furniture")
    x_in: float = Field(description="South-west corner x, inches from the west wall")
    y_in: float = Field(description="South-west corner y, inches from the south wall")
    rotation: int = Field(description="0, 90, 180 or 270")
    reason: str = Field(description="One short sentence on why this item and spot")


class Accessory(BaseModel):
    item_id: str = Field(description="Catalog id of a TV, wall art or table lamp")
    reason: str


class DesignPlan(BaseModel):
    summary: str = Field(description="Two or three sentences describing the design")
    placements: list[PlannedItem] = Field(description="Every floor item, including owned furniture")
    accessories: list[Accessory] = Field(description="TV, wall art and table lamps")
    notes: str = Field(description="Anything that could not fit or trade-offs made; empty string if none")
