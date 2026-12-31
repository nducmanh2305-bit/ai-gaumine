"""Project lifecycle package for the 4-stage studio workflow."""

from .boq_exporter import export_boq_xlsx
from .iso_qa import check_drawing_against_iso, parse_iso_layers
from .models import (
    ATTACH_DIRS,
    PlotInfo,
    ProjectData,
    RoomMeasurement,
    build_concept_handoff_summary,
    qcvn_max_coverage_pct,
    slugify_name,
)
from .sketch_markup import MarkupStroke, render_markup_png, save_markup_to_project
from .sketch_parser import (
    build_land_title_prompt,
    build_program_layout_prompt,
    build_sketch_prompt,
    encode_image_file_b64,
    load_document_for_vision,
    parse_land_title,
    parse_sketch_rooms,
)
from .storage import (
    export_survey_report,
    import_site_photos,
    list_projects,
    load_project,
    project_dir,
    resolve_projects_dir,
    save_project,
)
from .survey_drawer import (
    compute_buildable_rect,
    compute_room_positions,
    detect_openings,
    detect_out_of_bounds_rooms,
    detect_room_overlaps,
    draw_plot_boundary,
    draw_room_schedule_table,
    draw_survey_floorplan,
    parse_symbol_sizes,
)
from .video_frames import VIDEO_EXTENSIONS, import_site_video

__all__ = [
    "ATTACH_DIRS",
    "MarkupStroke",
    "PlotInfo",
    "ProjectData",
    "RoomMeasurement",
    "VIDEO_EXTENSIONS",
    "build_concept_handoff_summary",
    "build_land_title_prompt",
    "build_program_layout_prompt",
    "build_sketch_prompt",
    "check_drawing_against_iso",
    "compute_buildable_rect",
    "compute_room_positions",
    "detect_openings",
    "detect_out_of_bounds_rooms",
    "detect_room_overlaps",
    "draw_plot_boundary",
    "draw_room_schedule_table",
    "draw_survey_floorplan",
    "encode_image_file_b64",
    "export_boq_xlsx",
    "export_survey_report",
    "import_site_photos",
    "import_site_video",
    "list_projects",
    "load_document_for_vision",
    "load_project",
    "parse_iso_layers",
    "parse_land_title",
    "parse_sketch_rooms",
    "parse_symbol_sizes",
    "project_dir",
    "qcvn_max_coverage_pct",
    "render_markup_png",
    "resolve_projects_dir",
    "save_markup_to_project",
    "save_project",
    "slugify_name",
]
