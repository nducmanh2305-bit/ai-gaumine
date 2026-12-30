"""Project lifecycle package for the 4-stage studio workflow."""

from .iso_qa import check_drawing_against_iso, fix_drawing_iso_layers, parse_iso_layers
from .models import ATTACH_DIRS, ProjectData, RoomMeasurement, slugify_name
from .sketch_parser import (
    build_sketch_prompt,
    encode_image_file_b64,
    parse_sketch_rooms,
)
from .storage import (
    import_site_photos,
    list_projects,
    load_project,
    resolve_projects_dir,
    save_project,
)
from .survey_drawer import compute_room_positions, detect_openings, draw_survey_floorplan
from .video_frames import VIDEO_EXTENSIONS, import_site_video

__all__ = [
    "ATTACH_DIRS",
    "ProjectData",
    "RoomMeasurement",
    "VIDEO_EXTENSIONS",
    "build_sketch_prompt",
    "check_drawing_against_iso",
    "compute_room_positions",
    "detect_openings",
    "draw_survey_floorplan",
    "encode_image_file_b64",
    "fix_drawing_iso_layers",
    "import_site_photos",
    "import_site_video",
    "list_projects",
    "load_project",
    "parse_iso_layers",
    "parse_sketch_rooms",
    "resolve_projects_dir",
    "save_project",
    "slugify_name",
]
