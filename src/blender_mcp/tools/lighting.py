"""Lighting, camera, aiming, and world configuration tools."""

from blender_mcp.bridge import request
from blender_mcp.tools._annotations import CREATE, MUTATE, READ_ONLY


def register_lighting_tools(mcp):
    @mcp.tool(annotations=READ_ONLY)
    def list_lights() -> dict:
        """List scene lights with type, energy, color, size, and spot settings."""
        return request("list_lights")

    @mcp.tool(annotations=CREATE)
    def create_light(
        name: str = "Light",
        light_type: str = "POINT",
        location: list[float] | None = None,
        rotation_euler: list[float] | None = None,
        energy: float | None = None,
        color: list[float] | None = None,
        size: float | None = None,
        spot_size: float | None = None,
        spot_blend: float | None = None,
    ) -> dict:
        """Create a POINT, SUN, SPOT, or AREA light with bounded energy and color values."""
        payload = {
            "name": name,
            "light_type": light_type,
            "location": location or [0, 0, 0],
            "rotation_euler": rotation_euler or [0, 0, 0],
            "energy": energy,
            "color": color,
            "size": size,
            "spot_size": spot_size,
            "spot_blend": spot_blend,
        }
        return request("create_light", {key: value for key, value in payload.items() if value is not None or key in {"name", "light_type", "location", "rotation_euler"}})

    @mcp.tool(annotations=MUTATE)
    def configure_light(
        name: str,
        energy: float | None = None,
        color: list[float] | None = None,
        size: float | None = None,
        spot_size: float | None = None,
        spot_blend: float | None = None,
        location: list[float] | None = None,
        rotation_euler: list[float] | None = None,
    ) -> dict:
        """Configure an existing light's energy, color, size, spot shape, or transform."""
        return request("configure_light", {
            "name": name,
            "energy": energy,
            "color": color,
            "size": size,
            "spot_size": spot_size,
            "spot_blend": spot_blend,
            "location": location,
            "rotation_euler": rotation_euler,
        })

    @mcp.tool(annotations=READ_ONLY)
    def list_cameras() -> dict:
        """List cameras with lens, sensor, clip, projection, and active-camera state."""
        return request("list_cameras")

    @mcp.tool(annotations=CREATE)
    def create_camera(
        name: str = "Camera",
        location: list[float] | None = None,
        rotation_euler: list[float] | None = None,
        lens: float = 50.0,
        sensor_width: float = 36.0,
        camera_type: str = "PERSP",
        ortho_scale: float | None = None,
        clip_start: float = 0.1,
        clip_end: float = 1000.0,
        target_point: list[float] | None = None,
        target_object: str | None = None,
        set_active: bool | None = None,
    ) -> dict:
        """Create a camera, optionally aiming it at a world point or object."""
        payload = {
            "name": name,
            "location": location or [0, -10, 0],
            "rotation_euler": rotation_euler or [1.5707963267948966, 0, 0],
            "lens": lens,
            "sensor_width": sensor_width,
            "camera_type": camera_type,
            "ortho_scale": ortho_scale,
            "clip_start": clip_start,
            "clip_end": clip_end,
            "target_point": target_point,
            "target_object": target_object,
            "set_active": set_active,
        }
        return request("create_camera", {key: value for key, value in payload.items() if value is not None or key in {"name", "camera_type", "lens", "sensor_width", "clip_start", "clip_end"}})

    @mcp.tool(annotations=MUTATE)
    def configure_camera(
        name: str,
        lens: float | None = None,
        sensor_width: float | None = None,
        camera_type: str | None = None,
        ortho_scale: float | None = None,
        clip_start: float | None = None,
        clip_end: float | None = None,
        location: list[float] | None = None,
        rotation_euler: list[float] | None = None,
        target_point: list[float] | None = None,
        target_object: str | None = None,
    ) -> dict:
        """Configure camera projection, lens, clipping, transform, or aim target."""
        return request("configure_camera", {
            "name": name,
            "lens": lens,
            "sensor_width": sensor_width,
            "camera_type": camera_type,
            "ortho_scale": ortho_scale,
            "clip_start": clip_start,
            "clip_end": clip_end,
            "location": location,
            "rotation_euler": rotation_euler,
            "target_point": target_point,
            "target_object": target_object,
        })

    @mcp.tool(annotations=MUTATE)
    def aim_camera(name: str, target_point: list[float] | None = None, target_object: str | None = None) -> dict:
        """Rotate a camera to look at a world-space point or scene object."""
        return request("aim_camera", {
            "name": name,
            "target_point": target_point,
            "target_object": target_object,
        })

    @mcp.tool(annotations=MUTATE)
    def set_active_camera(name: str) -> dict:
        """Set the active scene camera."""
        return request("set_active_camera", {"name": name})

    @mcp.tool(annotations=READ_ONLY)
    def get_world_settings() -> dict:
        """Inspect the active scene world color, node background color, and strength."""
        return request("get_world_settings")

    @mcp.tool(annotations=MUTATE)
    def set_world_background(
        color: list[float] | None = None,
        strength: float = 1.0,
        world_name: str | None = None,
    ) -> dict:
        """Create or configure a node-based world background color and strength."""
        return request("set_world_background", {
            "color": color or [0.05, 0.05, 0.05],
            "strength": strength,
            "world_name": world_name,
        })