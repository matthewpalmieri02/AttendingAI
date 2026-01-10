"""
Migration Helper for AttendingAI
Helps transition from old feature_toggles.py to grouped_feature_toggles.py
Run this once to ensure smooth migration
"""

import json
from pathlib import Path

def migrate_feature_toggles():
    """
    Migrate old feature toggles to new grouped format
    This preserves user's existing settings
    """
    addon_dir = Path(__file__).parent
    old_file = addon_dir / "feature_toggles.json"
    new_file = addon_dir / "feature_toggles.json"  # Same file, new format
    
    # If file doesn't exist, nothing to migrate
    if not old_file.exists():
        print("[Migration] No existing toggles file found. Using defaults.")
        return True
    
    try:
        # Load existing toggles
        with open(old_file, 'r') as f:
            old_toggles = json.load(f)
        
        print(f"[Migration] Found {len(old_toggles)} existing feature toggles")
        
        # The new grouped system can read the old format automatically
        # because load_grouped_toggles() reads the flat format and applies it
        # So we just need to verify the file is valid
        
        # Check if it's already in the new format (has nested structure)
        is_new_format = any(
            isinstance(value, dict) and 'features' in value 
            for value in old_toggles.values()
        )
        
        if is_new_format:
            print("[Migration] Toggles already in new grouped format")
            return True
        
        # Old format detected - the system will handle it automatically
        print("[Migration] Old format detected - will be handled automatically by grouped system")
        return True
        
    except json.JSONDecodeError:
        print("[Migration] Warning: Could not parse toggles file. Will use defaults.")
        return False
    except Exception as e:
        print(f"[Migration] Error during migration: {e}")
        return False


def update_imports_in_file(filepath):
    """
    Helper function to update imports in a Python file
    Changes: from .feature_toggles import X
    To: from .grouped_feature_toggles import X
    
    Args:
        filepath: Path to the Python file to update
    
    Returns:
        bool: True if changes were made
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Check if update is needed
        if 'from .feature_toggles import' not in content:
            return False
        
        # Replace the import
        new_content = content.replace(
            'from .feature_toggles import',
            'from .grouped_feature_toggles import'
        )
        
        # Write back
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)
        
        print(f"[Migration] Updated imports in {filepath.name}")
        return True
        
    except Exception as e:
        print(f"[Migration] Error updating {filepath}: {e}")
        return False


def scan_and_update_all_files():
    """
    Scan all Python files in the addon and update imports
    USE WITH CAUTION - backs up files first
    """
    addon_dir = Path(__file__).parent
    python_files = list(addon_dir.glob("*.py"))
    
    # Files to skip (already updated or don't need update)
    skip_files = {
        'migration_helper.py',
        'grouped_feature_toggles.py',
        'grouped_toggles_ui.py',
        'feature_toggles.py',  # Keep old file for reference
    }
    
    updated_count = 0
    
    for filepath in python_files:
        if filepath.name in skip_files:
            continue
        
        # Create backup
        backup_path = filepath.with_suffix('.py.backup')
        try:
            import shutil
            shutil.copy2(filepath, backup_path)
        except:
            print(f"[Migration] Warning: Could not create backup for {filepath.name}")
            continue
        
        # Update imports
        if update_imports_in_file(filepath):
            updated_count += 1
    
    print(f"[Migration] Updated imports in {updated_count} files")
    print("[Migration] Backup files created with .py.backup extension")
    
    return updated_count


def verify_migration():
    """
    Verify that migration was successful
    Returns a report of the migration status
    """
    addon_dir = Path(__file__).parent
    
    report = {
        'status': 'unknown',
        'toggles_file_exists': False,
        'grouped_module_exists': False,
        'old_imports_remaining': [],
        'message': ''
    }
    
    # Check if toggles file exists
    toggles_file = addon_dir / "feature_toggles.json"
    report['toggles_file_exists'] = toggles_file.exists()
    
    # Check if grouped module exists
    grouped_module = addon_dir / "grouped_feature_toggles.py"
    report['grouped_module_exists'] = grouped_module.exists()
    
    # Scan for old imports
    python_files = list(addon_dir.glob("*.py"))
    for filepath in python_files:
        if filepath.name in {'migration_helper.py', 'feature_toggles.py'}:
            continue
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            
            if 'from .feature_toggles import' in content:
                report['old_imports_remaining'].append(filepath.name)
        except:
            pass
    
    # Determine status
    if not report['grouped_module_exists']:
        report['status'] = 'error'
        report['message'] = 'Grouped feature toggles module not found!'
    elif report['old_imports_remaining']:
        report['status'] = 'incomplete'
        report['message'] = f"Found old imports in: {', '.join(report['old_imports_remaining'])}"
    else:
        report['status'] = 'success'
        report['message'] = 'Migration complete! All files updated.'
    
    return report


def print_migration_report():
    """Print a detailed migration report"""
    print("\n" + "="*70)
    print("AttendingAI - Feature Toggles Migration Report")
    print("="*70)
    
    report = verify_migration()
    
    print(f"\nStatus: {report['status'].upper()}")
    print(f"Message: {report['message']}")
    
    print(f"\nDetails:")
    print(f"  Toggles file exists: {report['toggles_file_exists']}")
    print(f"  Grouped module exists: {report['grouped_module_exists']}")
    
    if report['old_imports_remaining']:
        print(f"  Files with old imports: {len(report['old_imports_remaining'])}")
        for filename in report['old_imports_remaining']:
            print(f"    - {filename}")
    else:
        print(f"  Files with old imports: 0 (All updated!)")
    
    print("\n" + "="*70)
    
    # Suggestions
    if report['status'] == 'incomplete':
        print("\nNext steps:")
        print("1. Run scan_and_update_all_files() to auto-update imports")
        print("2. Or manually update the files listed above")
        print("3. Replace: from .feature_toggles import")
        print("   With: from .grouped_feature_toggles import")
    elif report['status'] == 'success':
        print("\n✓ Migration complete! No further action needed.")
    
    return report


# Quick migration function to run from Anki console
def quick_migrate():
    """
    Quick migration - run this from Anki's debug console
    
    Usage:
        from attending_ai.migration_helper import quick_migrate
        quick_migrate()
    """
    print("\n[AttendingAI] Starting quick migration...\n")
    
    # Step 1: Migrate toggles data
    migrate_feature_toggles()
    
    # Step 2: Show report
    report = print_migration_report()
    
    # Step 3: Offer to auto-update
    if report['status'] == 'incomplete':
        print("\n[AttendingAI] Would you like to auto-update imports?")
        print("[AttendingAI] Run: scan_and_update_all_files()")
    
    return report


if __name__ == "__main__":
    # If run directly (not from Anki), just show report
    print_migration_report()
