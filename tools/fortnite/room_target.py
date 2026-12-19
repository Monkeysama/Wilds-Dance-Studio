"""Wilds Base_ATOS_Emit_FX_Detail_DetailColLayer, 960-byte material layout."""
from dxil_splice import Layout
from splice_targets import MULTIBLEND, multiblend_find, multiblend_splice


# This preset omits the two MultiBlend textures, but has the same surface outputs.
ROOM = Layout(MULTIBLEND.texture_order[:18] + MULTIBLEND.texture_order[20:],
              table_row=60, root_row=33, cbv_detect='table', table='row')


def splice(native, compiled):
    return multiblend_splice(native, compiled, layout=ROOM)


TARGETS = {'room': (multiblend_find, splice)}
