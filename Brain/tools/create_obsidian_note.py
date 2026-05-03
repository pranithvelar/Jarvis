"""
Obsidian note creation tool for VELAR
"""

import os
from datetime import datetime


def create_obsidian_note(title: str, content: str) -> str:
    """
    Create an Obsidian note.
    
    Args:
        title: Title of the note
        content: Content to write in the note
        
    Returns:
        Path to created note
    """
    from Tools.obsidian_integration import get_obsidian_manager
    
    manager = get_obsidian_manager()
    
    # Add timestamp
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    markdown_content = f"""# {title}

> Created by VELAR on {timestamp}

{content}

---

**Tags:** #velar #notes
"""
    
    note_path = manager.create_note(title, markdown_content,folder="VELAR_Notes")
    
    return f"Note '{title}' created at: {note_path}"
