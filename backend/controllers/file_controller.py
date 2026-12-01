"""
File Controller - handles static file serving
"""
from flask import Blueprint, send_from_directory, current_app
from utils import error_response, not_found
from utils.path_utils import find_file_with_prefix
import os
from pathlib import Path
from werkzeug.utils import secure_filename

file_bp = Blueprint('files', __name__, url_prefix='/files')


def _is_safe_segment(segment: str) -> bool:
    return bool(
        segment
        and segment not in ('.', '..')
        and '/' not in segment
        and '\\' not in segment
        and '\x00' not in segment
    )


@file_bp.route('/<project_id>/<file_type>/<filename>', methods=['GET'])
def serve_file(project_id, file_type, filename):
    """
    GET /files/{project_id}/{type}/{filename} - Serve static files
    
    Args:
        project_id: Project UUID
        file_type: 'template' or 'pages'
        filename: File name
    """
    try:
        if file_type not in ['template', 'pages', 'materials', 'exports']:
            return not_found('File')
        if not _is_safe_segment(project_id) or not _is_safe_segment(filename):
            return error_response('INVALID_PATH', 'Invalid file path', 403)
        
        # Construct file path
        upload_root = Path(current_app.config['UPLOAD_FOLDER']).resolve()
        file_dir = (upload_root / project_id / file_type).resolve()
        file_path = (file_dir / filename).resolve()
        if not file_dir.is_relative_to(upload_root) or not file_path.is_relative_to(file_dir):
            return error_response('INVALID_PATH', 'Invalid file path', 403)
        
        # Check if directory and file exist
        if not file_dir.exists() or not file_path.is_file():
            return not_found('File')
        
        # Serve file
        return send_from_directory(str(file_dir), filename)
    
    except Exception:
        return error_response('SERVER_ERROR', 'Internal server error', 500)


@file_bp.route('/user-templates/<template_id>/<filename>', methods=['GET'])
def serve_user_template(template_id, filename):
    """
    GET /files/user-templates/{template_id}/{filename} - Serve user template files
    
    Args:
        template_id: Template UUID
        filename: File name
    """
    try:
        if not _is_safe_segment(template_id) or not _is_safe_segment(filename):
            return error_response('INVALID_PATH', 'Invalid file path', 403)

        templates_root = (Path(current_app.config['UPLOAD_FOLDER']) / 'user-templates').resolve()
        file_dir = (templates_root / template_id).resolve()
        file_path = (file_dir / filename).resolve()
        if not file_dir.is_relative_to(templates_root) or not file_path.is_relative_to(file_dir):
            return error_response('INVALID_PATH', 'Invalid file path', 403)
        
        if not file_dir.exists() or not file_path.is_file():
            return not_found('File')
        
        # Serve file
        return send_from_directory(str(file_dir), filename)
    
    except Exception:
        return error_response('SERVER_ERROR', 'Internal server error', 500)


@file_bp.route('/materials/<filename>', methods=['GET'])
def serve_global_material(filename):
    """
    GET /files/materials/{filename} - Serve global material files (not bound to a project)
    
    Args:
        filename: File name
    """
    try:
        safe_filename = secure_filename(filename)
        if not safe_filename:
            return not_found('File')
        # Construct file path
        file_dir = os.path.join(
            current_app.config['UPLOAD_FOLDER'],
            'materials'
        )
        
        # Check if directory exists
        if not os.path.exists(file_dir):
            return not_found('File')
        
        # Check if file exists
        file_path = os.path.join(file_dir, safe_filename)
        if not os.path.exists(file_path):
            return not_found('File')
        
        # Serve file
        return send_from_directory(file_dir, safe_filename)
    
    except Exception:
        return error_response('SERVER_ERROR', 'Internal server error', 500)


@file_bp.route('/mineru/<extract_id>/<path:filepath>', methods=['GET'])
def serve_mineru_file(extract_id, filepath):
    """
    GET /files/mineru/{extract_id}/{filepath} - Serve MinerU extracted files.

    Args:
        extract_id: Extract UUID
        filepath: Relative file path within the extract
    """
    try:
        if not _is_safe_segment(extract_id):
            return error_response('INVALID_PATH', 'Invalid file path', 403)

        mineru_base = (Path(current_app.config['UPLOAD_FOLDER']) / 'mineru_files').resolve()
        resolved_root_dir = (mineru_base / extract_id).resolve()
        if not resolved_root_dir.is_relative_to(mineru_base):
            return error_response('INVALID_PATH', 'Invalid file path', 403)

        full_path = resolved_root_dir / filepath

        try:
            # Check if the path is trying to escape the extract root directory
            resolved_full_path = full_path.resolve()
            if not resolved_full_path.is_relative_to(resolved_root_dir):
                return error_response('INVALID_PATH', 'Invalid file path', 403)
        except Exception:
            # If we can't resolve the path at all, it's invalid
            return error_response('INVALID_PATH', 'Invalid file path', 403)

        # Try to find file with prefix matching
        matched_path = find_file_with_prefix(full_path)
        
        if matched_path is not None:
            # Additional security check for matched path
            try:
                resolved_matched_path = matched_path.resolve(strict=True)
                
                # Verify the matched file is still within the root directory
                if not resolved_matched_path.is_relative_to(resolved_root_dir):
                    return error_response('INVALID_PATH', 'Invalid file path', 403)
            except FileNotFoundError:
                return not_found('File')
            except Exception:
                return error_response('INVALID_PATH', 'Invalid file path', 403)
            
            return send_from_directory(str(matched_path.parent), matched_path.name)

        return not_found('File')
    except Exception:
        return error_response('SERVER_ERROR', 'Internal server error', 500)

