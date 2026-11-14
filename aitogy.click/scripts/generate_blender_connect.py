"""
Generate a high-detail 3D Cyber-Physical Digital Twin for Aitogy Connect using Blender 5.2 LTS.

Run via:
  /Applications/Blender.app/Contents/MacOS/Blender -b -P scripts/generate_blender_connect.py

Outputs:
  - frontend/assets/blender/connect_twin.blend
  - frontend/assets/blender/connect_twin.glb
  - frontend/js/blender-assets.js (bundled base64 GLB + 3D anchor/camera storytelling data)
"""

import base64
import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BLENDER_DIR = PROJECT_ROOT / "frontend" / "assets" / "blender"
JS_OUT = PROJECT_ROOT / "frontend" / "js" / "blender-assets.js"


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_material_transparency(material, alpha):
    if not alpha < 1.0:
        return
    if hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
    elif hasattr(material, "blend_method"):
        material.blend_method = "BLEND"


def make_material(
    name: str,
    base_color=(0.06, 0.42, 0.39, 1.0),
    metallic=0.1,
    roughness=0.65,
    emission_color=None,
    emission_strength=0.0,
    alpha=1.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True

    em_boost = min(0.38, emission_strength * 0.18) if emission_color else 0.0
    base_alpha = base_color[3] if len(base_color) > 3 else 1.0
    mat.diffuse_color = (
        min(1.0, base_color[0] + (emission_color[0] * em_boost if emission_color else 0.0)),
        min(1.0, base_color[1] + (emission_color[1] * em_boost if emission_color else 0.0)),
        min(1.0, base_color[2] + (emission_color[2] * em_boost if emission_color else 0.0)),
        alpha if alpha < 1.0 else base_alpha,
    )
    mat.metallic = metallic
    mat.roughness = roughness

    nodes = mat.node_tree.nodes
    bsdf = nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = base_color
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = alpha
        if emission_color and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emission_color[:3], 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    set_material_transparency(mat, alpha)
    return mat


def link_obj(obj, parent=None):
    if obj.name not in bpy.context.collection.objects:
        bpy.context.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def build_materials():
    return {
        "pedestal": make_material("Mat_Pedestal", base_color=(0.04, 0.09, 0.11, 1.0), metallic=0.75, roughness=0.32),
        "pedestal_top": make_material("Mat_PedestalTop", base_color=(0.06, 0.13, 0.15, 1.0), metallic=0.45, roughness=0.4),
        "neon_teal": make_material("Mat_NeonTeal", base_color=(0.18, 0.83, 0.75, 1.0), emission_color=(0.18, 0.83, 0.75), emission_strength=4.5),
        "neon_cyan": make_material("Mat_NeonCyan", base_color=(0.22, 0.74, 0.97, 1.0), emission_color=(0.22, 0.74, 0.97), emission_strength=5.0),
        "neon_amber": make_material("Mat_NeonAmber", base_color=(0.98, 0.75, 0.14, 1.0), emission_color=(0.98, 0.75, 0.14), emission_strength=4.0),
        "neon_red": make_material("Mat_NeonRed", base_color=(0.96, 0.25, 0.35, 1.0), emission_color=(0.96, 0.25, 0.35), emission_strength=3.5),
        "pcb_green": make_material("Mat_PCBGreen", base_color=(0.02, 0.28, 0.20, 1.0), metallic=0.08, roughness=0.48),
        "pcb_dark": make_material("Mat_PCBDark", base_color=(0.05, 0.08, 0.09, 1.0), metallic=0.15, roughness=0.55),
        "gold_pin": make_material("Mat_GoldPin", base_color=(0.92, 0.76, 0.28, 1.0), metallic=0.92, roughness=0.22),
        "aluminum_dark": make_material("Mat_AluDark", base_color=(0.12, 0.15, 0.17, 1.0), metallic=0.88, roughness=0.38),
        "aluminum_silver": make_material("Mat_AluSilver", base_color=(0.78, 0.82, 0.85, 1.0), metallic=0.92, roughness=0.25),
        "chip_silicon": make_material("Mat_ChipSilicon", base_color=(0.08, 0.10, 0.11, 1.0), metallic=0.6, roughness=0.28),
        "usb_blue": make_material("Mat_USBBlue", base_color=(0.05, 0.35, 0.82, 1.0), metallic=0.1, roughness=0.5),
        "glass_terminal": make_material("Mat_GlassTerminal", base_color=(0.03, 0.12, 0.14, 0.82), metallic=0.1, roughness=0.15, alpha=0.82),
        "terminal_screen": make_material("Mat_TerminalScreen", base_color=(0.02, 0.08, 0.09, 0.95), emission_color=(0.12, 0.75, 0.68), emission_strength=1.8, alpha=0.95),
        "cable_rubber": make_material("Mat_CableRubber", base_color=(0.06, 0.08, 0.09, 1.0), metallic=0.05, roughness=0.7),
        "din_casing": make_material("Mat_DINCasing", base_color=(0.15, 0.18, 0.20, 1.0), metallic=0.7, roughness=0.4),
    }


def add_bmesh_cube(bm, center, size, rot_euler=(0, 0, 0)):
    rot_mat = Euler(rot_euler).to_matrix().to_4x4()
    trans_mat = Matrix.Translation(Vector(center))
    scale_mat = Matrix.Diagonal((*size, 1.0))
    mat = trans_mat @ rot_mat @ scale_mat
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat)


def add_bmesh_cylinder(bm, center, radius, height, segments=16, rot_euler=(0, 0, 0)):
    rot_mat = Euler(rot_euler).to_matrix().to_4x4()
    trans_mat = Matrix.Translation(Vector(center))
    mat = trans_mat @ rot_mat
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=height,
        matrix=mat,
    )


def create_mesh_object(name, bm, material, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    if material:
        obj.data.materials.append(material)
    return link_obj(obj, parent)


def build_cyber_pedestal(root, mats):
    """Modern beveled cyber pedestal with illuminated floor neon."""
    bm = bmesh.new()
    # Main platform
    add_bmesh_cube(bm, (0, 0, -0.15), (5.2, 3.6, 0.3))
    # Beveled secondary riser
    add_bmesh_cube(bm, (0, 0, 0.02), (4.8, 3.2, 0.08))
    create_mesh_object("Pedestal_Base", bm, mats["pedestal"], root)

    # Glowing border neon
    bm_neon = bmesh.new()
    add_bmesh_cube(bm_neon, (0, -1.62, -0.01), (5.0, 0.04, 0.03))
    add_bmesh_cube(bm_neon, (0, 1.62, -0.01), (5.0, 0.04, 0.03))
    add_bmesh_cube(bm_neon, (-2.52, 0, -0.01), (0.04, 3.2, 0.03))
    add_bmesh_cube(bm_neon, (2.52, 0, -0.01), (0.04, 3.2, 0.03))
    create_mesh_object("Pedestal_NeonBorder", bm_neon, mats["neon_teal"], root)

    # Micro floor grid accents
    bm_grid = bmesh.new()
    for x in (-1.8, -0.9, 0, 0.9, 1.8):
        add_bmesh_cube(bm_grid, (x, 0, 0.065), (0.012, 2.8, 0.005))
    for y in (-1.2, -0.6, 0, 0.6, 1.2):
        add_bmesh_cube(bm_grid, (0, y, 0.065), (4.4, 0.012, 0.005))
    create_mesh_object("Pedestal_GridTraces", bm_grid, mats["neon_cyan"], root)


def build_raspberry_pi(root, mats, origin=(0.85, -0.2, 0.08)):
    """High-detail Raspberry Pi 5 board with SoC heatsink, ports, GPIO, and LEDs."""
    ox, oy, oz = origin
    pi_root = bpy.data.objects.new("RaspberryPi_Unit", None)
    link_obj(pi_root, root)

    # 1. Main Green/Dark PCB Substrate (85mm x 56mm x 1.6mm scaled x10 -> 0.85 x 0.56 x 0.016)
    bm_pcb = bmesh.new()
    add_bmesh_cube(bm_pcb, (ox, oy, oz + 0.015), (0.92, 0.62, 0.024))
    create_mesh_object("RPi_PCB", bm_pcb, mats["pcb_green"], pi_root)

    # 2. Broadcom SoC Processor Chip
    bm_chip = bmesh.new()
    cx, cy, cz = ox - 0.12, oy - 0.02, oz + 0.03
    add_bmesh_cube(bm_chip, (cx, cy, cz), (0.18, 0.18, 0.014))
    create_mesh_object("RPi_SoC_Chip", bm_chip, mats["chip_silicon"], pi_root)

    # 3. Aluminum Finned Heatsink on top of SoC
    bm_sink = bmesh.new()
    # Heatsink base plate
    add_bmesh_cube(bm_sink, (cx, cy, cz + 0.016), (0.22, 0.22, 0.012))
    # Heatsink fins (7 cooling fins)
    for i in range(7):
        fy = cy - 0.09 + i * 0.03
        add_bmesh_cube(bm_sink, (cx, fy, cz + 0.048), (0.22, 0.007, 0.052))
    create_mesh_object("RPi_Heatsink", bm_sink, mats["aluminum_dark"], pi_root)

    # 4. GPIO 40-Pin Header (2 rows of 20 pins)
    bm_gpio_base = bmesh.new()
    gx, gy, gz = ox, oy + 0.24, oz + 0.03
    add_bmesh_cube(bm_gpio_base, (gx, gy, gz), (0.58, 0.065, 0.026))
    create_mesh_object("RPi_GPIO_Base", bm_gpio_base, mats["pcb_dark"], pi_root)

    bm_pins = bmesh.new()
    for row in range(2):
        py = gy - 0.015 + row * 0.03
        for col in range(20):
            px = gx - 0.26 + col * 0.027
            add_bmesh_cylinder(bm_pins, (px, py, gz + 0.036), radius=0.0035, height=0.048, segments=8)
    create_mesh_object("RPi_GPIO_Pins", bm_pins, mats["gold_pin"], pi_root)

    # 5. Ethernet Port (Metal RJ45 jack + Status LEDs)
    bm_eth = bmesh.new()
    ex, ey, ez = ox + 0.38, oy - 0.18, oz + 0.08
    add_bmesh_cube(bm_eth, (ex, ey, ez), (0.22, 0.17, 0.14))
    create_mesh_object("RPi_Ethernet_Port", bm_eth, mats["aluminum_silver"], pi_root)

    # Ethernet LED Indicators (Green link & Amber activity)
    bm_eth_led = bmesh.new()
    add_bmesh_cube(bm_eth_led, (ex + 0.112, ey - 0.04, ez + 0.04), (0.01, 0.02, 0.015))
    create_mesh_object("RPi_Eth_LED_Link", bm_eth_led, mats["neon_teal"], pi_root)

    bm_eth_amber = bmesh.new()
    add_bmesh_cube(bm_eth_amber, (ex + 0.112, ey + 0.04, ez + 0.04), (0.01, 0.02, 0.015))
    create_mesh_object("RPi_Eth_LED_Act", bm_eth_amber, mats["neon_amber"], pi_root)

    # 6. Dual USB 3.0 & Dual USB 2.0 Jacks
    bm_usb = bmesh.new()
    ux1, uy1, uz1 = ox + 0.38, oy + 0.02, oz + 0.085
    add_bmesh_cube(bm_usb, (ux1, uy1, uz1), (0.20, 0.15, 0.15))
    ux2, uy2, uz2 = ox + 0.38, oy + 0.18, oz + 0.085
    add_bmesh_cube(bm_usb, (ux2, uy2, uz2), (0.20, 0.15, 0.15))
    create_mesh_object("RPi_USB_Casing", bm_usb, mats["aluminum_silver"], pi_root)

    # USB 3.0 Blue Inserts
    bm_usb_inserts = bmesh.new()
    add_bmesh_cube(bm_usb_inserts, (ux1 + 0.09, uy1, uz1 - 0.03), (0.015, 0.12, 0.018))
    add_bmesh_cube(bm_usb_inserts, (ux1 + 0.09, uy1, uz1 + 0.03), (0.015, 0.12, 0.018))
    create_mesh_object("RPi_USB_Inserts", bm_usb_inserts, mats["usb_blue"], pi_root)

    # 7. Board Status SMD LEDs (PWR Red, ACT Green, P2P Teal)
    bm_leds = bmesh.new()
    lx, ly, lz = ox - 0.38, oy - 0.22, oz + 0.03
    add_bmesh_cube(bm_leds, (lx, ly, lz), (0.02, 0.015, 0.008))
    create_mesh_object("RPi_LED_Power", bm_leds, mats["neon_red"], pi_root)

    bm_leds_act = bmesh.new()
    add_bmesh_cube(bm_leds_act, (lx + 0.04, ly, lz), (0.02, 0.015, 0.008))
    create_mesh_object("RPi_LED_Act", bm_leds_act, mats["neon_teal"], pi_root)

    bm_leds_p2p = bmesh.new()
    add_bmesh_cube(bm_leds_p2p, (lx + 0.08, ly, lz), (0.02, 0.015, 0.008))
    create_mesh_object("RPi_LED_P2P", bm_leds_p2p, mats["neon_cyan"], pi_root)

    return pi_root


def build_industrial_gateway(root, mats, origin=(-1.25, -0.15, 0.08)):
    """Rugged DIN-rail Linux edge gateway with cooling ribs, SMA antenna, and OLED screen."""
    ox, oy, oz = origin
    gw_root = bpy.data.objects.new("IndustrialGateway_Unit", None)
    link_obj(gw_root, root)

    # 1. Extruded Aluminum Casing
    bm_case = bmesh.new()
    add_bmesh_cube(bm_case, (ox, oy, oz + 0.25), (0.55, 0.65, 0.48))
    # Cooling ribs
    for i in range(5):
        rx = ox - 0.2 + i * 0.1
        add_bmesh_cube(bm_case, (rx, oy + 0.33, oz + 0.25), (0.04, 0.02, 0.44))
        add_bmesh_cube(bm_case, (rx, oy - 0.33, oz + 0.25), (0.04, 0.02, 0.44))
    create_mesh_object("Gateway_Chassis", bm_case, mats["din_casing"], gw_root)

    # 2. SMA Antenna
    bm_ant = bmesh.new()
    ax, ay, az = ox - 0.16, oy - 0.22, oz + 0.49
    # Connector brass ring
    add_bmesh_cylinder(bm_ant, (ax, ay, az + 0.03), radius=0.018, height=0.06, segments=12)
    # Antenna rubber mast
    add_bmesh_cylinder(bm_ant, (ax, ay, az + 0.24), radius=0.012, height=0.38, segments=12)
    # Tip cap
    add_bmesh_cylinder(bm_ant, (ax, ay, az + 0.44), radius=0.015, height=0.04, segments=12)
    create_mesh_object("Gateway_Antenna", bm_ant, mats["cable_rubber"], gw_root)

    # 3. Status OLED Display Panel
    bm_screen = bmesh.new()
    sx, sy, sz = ox, oy - 0.328, oz + 0.28
    add_bmesh_cube(bm_screen, (sx, sy, sz), (0.28, 0.01, 0.16))
    create_mesh_object("Gateway_OLED_Screen", bm_screen, mats["terminal_screen"], gw_root)

    # Status LEDs
    for idx, col in enumerate((mats["neon_teal"], mats["neon_cyan"], mats["neon_amber"])):
        led_bm = bmesh.new()
        lx = ox - 0.12 + idx * 0.06
        add_bmesh_cylinder(led_bm, (lx, oy - 0.33, oz + 0.12), radius=0.009, height=0.01, rot_euler=(math.pi / 2, 0, 0))
        create_mesh_object(f"Gateway_LED_{idx}", led_bm, col, gw_root)

    return gw_root


def build_holographic_terminal(root, mats, origin=(0.0, 0.55, 0.82)):
    """Curved floating holographic cyber terminal displaying WebRTC P2P shell session."""
    ox, oy, oz = origin
    term_root = bpy.data.objects.new("HolographicTerminal_Unit", None)
    link_obj(term_root, root)

    # 1. Main Curved Glass Display Pane
    bm_glass = bmesh.new()
    add_bmesh_cube(bm_glass, (ox, oy, oz), (1.85, 0.025, 1.15), rot_euler=(-0.14, 0, 0))
    create_mesh_object("Terminal_GlassPane", bm_glass, mats["glass_terminal"], term_root)

    # 2. Glowing Neon Border Frame
    bm_frame = bmesh.new()
    # Top & bottom frame rails
    add_bmesh_cube(bm_frame, (ox, oy - 0.08, oz + 0.58), (1.87, 0.035, 0.025), rot_euler=(-0.14, 0, 0))
    add_bmesh_cube(bm_frame, (ox, oy + 0.08, oz - 0.58), (1.87, 0.035, 0.025), rot_euler=(-0.14, 0, 0))
    # Left & right frame rails
    add_bmesh_cube(bm_frame, (ox - 0.93, oy, oz), (0.025, 0.035, 1.18), rot_euler=(-0.14, 0, 0))
    add_bmesh_cube(bm_frame, (ox + 0.93, oy, oz), (0.025, 0.035, 1.18), rot_euler=(-0.14, 0, 0))
    create_mesh_object("Terminal_Frame", bm_frame, mats["neon_teal"], term_root)

    # 3. Terminal Window Control Buttons (Red, Yellow, Green dots)
    bm_dots = bmesh.new()
    bx, by, bz = ox - 0.82, oy - 0.07, oz + 0.51
    add_bmesh_cylinder(bm_dots, (bx, by, bz), radius=0.02, height=0.015, rot_euler=(math.pi / 2 - 0.14, 0, 0))
    add_bmesh_cylinder(bm_dots, (bx + 0.055, by, bz), radius=0.02, height=0.015, rot_euler=(math.pi / 2 - 0.14, 0, 0))
    add_bmesh_cylinder(bm_dots, (bx + 0.11, by, bz), radius=0.02, height=0.015, rot_euler=(math.pi / 2 - 0.14, 0, 0))
    create_mesh_object("Terminal_WindowDots", bm_dots, mats["neon_amber"], term_root)

    # 4. Simulated Shell Text Lines in 3D (Glowing data bars)
    bm_lines = bmesh.new()
    # Prompt line
    add_bmesh_cube(bm_lines, (ox - 0.45, oy - 0.05, oz + 0.38), (0.75, 0.008, 0.024), rot_euler=(-0.14, 0, 0))
    # Status line 1
    add_bmesh_cube(bm_lines, (ox - 0.30, oy - 0.03, oz + 0.26), (1.05, 0.008, 0.018), rot_euler=(-0.14, 0, 0))
    # Status line 2
    add_bmesh_cube(bm_lines, (ox - 0.20, oy - 0.01, oz + 0.15), (1.25, 0.008, 0.018), rot_euler=(-0.14, 0, 0))
    # Status line 3
    add_bmesh_cube(bm_lines, (ox - 0.38, oy + 0.01, oz + 0.04), (0.90, 0.008, 0.018), rot_euler=(-0.14, 0, 0))
    # Prompt active cursor
    add_bmesh_cube(bm_lines, (ox - 0.65, oy + 0.03, oz - 0.08), (0.35, 0.008, 0.022), rot_euler=(-0.14, 0, 0))
    add_bmesh_cube(bm_lines, (ox - 0.44, oy + 0.03, oz - 0.08), (0.03, 0.01, 0.03), rot_euler=(-0.14, 0, 0))
    create_mesh_object("Terminal_CodeLines", bm_lines, mats["neon_cyan"], term_root)

    # 5. Base Projection Emitter Base
    bm_proj = bmesh.new()
    add_bmesh_cylinder(bm_proj, (ox, oy + 0.05, 0.09), radius=0.28, height=0.06)
    add_bmesh_cylinder(bm_proj, (ox, oy + 0.05, 0.13), radius=0.22, height=0.03)
    create_mesh_object("Terminal_Projector_Base", bm_proj, mats["aluminum_dark"], term_root)

    bm_proj_beam = bmesh.new()
    add_bmesh_cylinder(bm_proj_beam, (ox, oy + 0.05, 0.15), radius=0.18, height=0.015)
    create_mesh_object("Terminal_Projector_Lens", bm_proj_beam, mats["neon_teal"], term_root)

    return term_root


def build_connecting_cables(root, mats):
    """Glowing fiber optic cables connecting the Raspberry Pi, Gateway, and Terminal."""
    bm_cables = bmesh.new()
    # Cable 1: Gateway -> Terminal Base
    for i in range(16):
        t = i / 15.0
        cx = -1.0 + t * 1.0
        cy = -0.15 + t * 0.70 + 0.15 * math.sin(t * math.pi)
        cz = 0.08 + 0.02 * math.sin(t * math.pi)
        add_bmesh_cylinder(bm_cables, (cx, cy, cz), radius=0.014, height=0.09, rot_euler=(0, math.pi / 2, 0.5))

    # Cable 2: Raspberry Pi -> Terminal Base
    for i in range(16):
        t = i / 15.0
        cx = 0.65 - t * 0.65
        cy = -0.15 + t * 0.70 - 0.12 * math.sin(t * math.pi)
        cz = 0.08 + 0.02 * math.sin(t * math.pi)
        add_bmesh_cylinder(bm_cables, (cx, cy, cz), radius=0.014, height=0.09, rot_euler=(0, math.pi / 2, -0.5))

    create_mesh_object("Conduit_Cables", bm_cables, mats["cable_rubber"], root)

    # Glowing data stream ribbons
    bm_stream = bmesh.new()
    for i in range(8):
        t = (i + 0.5) / 8.0
        cx1 = -1.0 + t * 1.0
        cy1 = -0.15 + t * 0.70 + 0.15 * math.sin(t * math.pi)
        add_bmesh_cube(bm_stream, (cx1, cy1, 0.095), (0.04, 0.02, 0.01))

        cx2 = 0.65 - t * 0.65
        cy2 = -0.15 + t * 0.70 - 0.12 * math.sin(t * math.pi)
        add_bmesh_cube(bm_stream, (cx2, cy2, 0.095), (0.04, 0.02, 0.01))
    create_mesh_object("Conduit_DataPackets", bm_stream, mats["neon_teal"], root)


def setup_lighting():
    """Setup studio lighting for preview and Blender visualization."""
    lights = []
    # Key light (Cool teal/cyan)
    key_data = bpy.data.lights.new(name="Light_Key", type="AREA")
    key_data.energy = 85.0
    key_data.size = 3.5
    key_data.color = (0.35, 0.85, 0.95)
    key_obj = bpy.data.objects.new("Light_Key", key_data)
    key_obj.location = (2.8, -3.2, 3.8)
    key_obj.rotation_euler = (0.78, 0.25, 0.65)
    link_obj(key_obj)
    lights.append(key_obj)

    # Fill light (Warm subtle amber)
    fill_data = bpy.data.lights.new(name="Light_Fill", type="AREA")
    fill_data.energy = 35.0
    fill_data.size = 4.0
    fill_data.color = (0.95, 0.75, 0.45)
    fill_obj = bpy.data.objects.new("Light_Fill", fill_data)
    fill_obj.location = (-3.2, -2.5, 2.5)
    fill_obj.rotation_euler = (0.85, -0.35, -0.75)
    link_obj(fill_obj)
    lights.append(fill_obj)

    # Rim light (Sharp neon teal back highlight)
    rim_data = bpy.data.lights.new(name="Light_Rim", type="SPOT")
    rim_data.energy = 140.0
    rim_data.spot_size = math.radians(65)
    rim_data.color = (0.15, 0.95, 0.85)
    rim_obj = bpy.data.objects.new("Light_Rim", rim_data)
    rim_obj.location = (0, 3.8, 3.2)
    rim_obj.rotation_euler = (-0.95, 0, math.pi)
    link_obj(rim_obj)
    lights.append(rim_obj)

    return lights


def main():
    print(f"Starting Blender {bpy.app.version_string} Aitogy Connect 3D Asset Generation...")
    clear_scene()

    BLENDER_DIR.mkdir(parents=True, exist_ok=True)
    JS_OUT.parent.mkdir(parents=True, exist_ok=True)

    root = bpy.data.objects.new("AitogyConnect_Twin", None)
    link_obj(root)

    mats = build_materials()

    build_cyber_pedestal(root, mats)
    build_raspberry_pi(root, mats, origin=(0.95, -0.25, 0.08))
    build_industrial_gateway(root, mats, origin=(-1.25, -0.25, 0.08))
    build_holographic_terminal(root, mats, origin=(0.0, 0.55, 0.82))
    build_connecting_cables(root, mats)

    lights = setup_lighting()

    # Save complete .blend file for inspections
    blend_path = BLENDER_DIR / "connect_twin.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"Saved: {blend_path}")

    # Remove temporary lights before GLB export
    for l in lights:
        if l and l.name in bpy.data.objects:
            bpy.data.objects.remove(l, do_unlink=True)

    # Export production GLB
    glb_path = BLENDER_DIR / "connect_twin.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_materials="EXPORT",
    )
    print(f"Exported: {glb_path} ({glb_path.stat().st_size:,} bytes)")

    glb_bytes = glb_path.read_bytes()
    glb_b64 = base64.b64encode(glb_bytes).decode("ascii")

    # 4-Chapter Storytelling Camera & Focus points
    # Three.js coordinate system: Y is UP, -Z is FORWARD, X is RIGHT.
    # Blender coordinate system: Z is UP, Y is FORWARD, X is RIGHT.
    # Conversion: three = [x, z, -y]
    def to_three(x, y, z):
        return [round(x, 3), round(z, 3), round(-y, 3)]

    meta = {
        "blenderVersion": bpy.app.version_string,
        "glbBytes": len(glb_bytes),
        "product": "Aitogy Connect",
        "anchors": {
            "raspberry_pi": to_three(0.95, -0.25, 0.16),
            "industrial_gateway": to_three(-1.25, -0.25, 0.32),
            "holographic_terminal": to_three(0.0, 0.55, 0.82),
            "data_bus": to_three(0.0, -0.15, 0.10),
            "pedestal_center": to_three(0.0, 0.0, 0.0),
        },
        "chapters": [
            {
                "id": "edge_device",
                "step": "01",
                "tag": "THIẾT BỊ BIÊN",
                "title": "Raspberry Pi & Linux Edge",
                "subtitle": "Agent siêu nhẹ, kết nối chỉ với một lệnh cài đặt.",
                "desc": "Aitogy Agent chạy trực tiếp trên nền Linux, tự động đo đạc mức sử dụng CPU, RAM, nhiệt độ SoC và địa chỉ IP mà không làm chậm thiết bị.",
                "camera": to_three(1.85, -1.35, 0.85),
                "target": to_three(0.95, -0.25, 0.18),
                "hotspot": "raspberry_pi",
            },
            {
                "id": "p2p_tunnel",
                "step": "02",
                "tag": "KẾT NỐI TRỰC TIẾP",
                "title": "WebRTC P2P Direct Tunnel",
                "subtitle": "Xuyên NAT tự động, không cần mở port hay VPN.",
                "desc": "Tự động thiết lập DataChannel ngang hàng (P2P) trực tiếp giữa trình duyệt và thiết bị Linux. Độ trễ cực thấp, không phụ thuộc máy chủ trung gian.",
                "camera": to_three(0.15, -1.75, 0.75),
                "target": to_three(0.0, -0.15, 0.14),
                "hotspot": "data_bus",
            },
            {
                "id": "sovereign_relay",
                "step": "03",
                "tag": "BẢO MẬT TỰ CHỦ",
                "title": "Hạ tầng TURN & Kiểm soát Riêng tư",
                "subtitle": "Tự vận hành máy chủ Relay, mã hóa đầu cuối E2EE.",
                "desc": "Khi thiết bị nằm sau mạng NAT đa lớp nghiêm ngặt, hệ thống tự động định tuyến qua máy chủ COTURN riêng biệt, bảo vệ dữ liệu 100% trong hạ tầng tự chủ.",
                "camera": to_three(-2.15, -1.85, 1.25),
                "target": to_three(-1.25, -0.25, 0.35),
                "hotspot": "industrial_gateway",
            },
            {
                "id": "browser_terminal",
                "step": "04",
                "tag": "ĐIỀU KHIỂN TRỰC TIẾP",
                "title": "Web Terminal & Quản trị Fleet",
                "subtitle": "Mở phiên tương tác dòng lệnh tức thì trên trình duyệt.",
                "desc": "Mở tab terminal tương tác mượt mà như đang cắm dây console trực tiếp vào bo mạch. Dễ dàng gán nhãn, theo dõi và quản lý hàng trăm thiết bị cùng lúc.",
                "camera": to_three(0.0, 1.85, 1.35),
                "target": to_three(0.0, 0.55, 0.82),
                "hotspot": "holographic_terminal",
            },
        ],
    }

    js_content = f"""// Auto-generated by scripts/generate_blender_connect.py using Blender {bpy.app.version_string}
export const BLENDER_META = {json.dumps(meta, indent=2)};

export const CONNECT_TWIN_GLB_B64 = "{glb_b64}";

export function decodeBlenderGLB() {{
    const binary = atob(CONNECT_TWIN_GLB_B64);
    const len = binary.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) {{
        bytes[i] = binary.charCodeAt(i);
    }}
    return bytes.buffer;
}}
"""
    JS_OUT.write_text(js_content, encoding="utf-8")
    print(f"SUCCESS: Generated {JS_OUT.name} ({len(js_content):,} bytes) with 4 Storytelling Chapters!")


if __name__ == "__main__":
    main()
