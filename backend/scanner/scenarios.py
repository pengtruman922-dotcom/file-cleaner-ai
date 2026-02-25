"""
6大预设场景的扫描逻辑
"""
import os
import hashlib
import logging
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# 扫描时跳过的目录
SKIP_DIRS = {"AppData", "node_modules", ".git", "__pycache__", ".venv", "venv"}
# 单次扫描最大文件数限制，防止卡死
MAX_SCAN_FILES = 10000

def _should_skip(dirpath: str) -> bool:
    """判断是否应跳过该目录"""
    parts = Path(dirpath).parts
    return bool(SKIP_DIRS.intersection(parts))


def _file_hash(filepath: str, chunk_size: int = 8192) -> str:
    """计算文件内容的 MD5 哈希（用于重复检测）"""
    h = hashlib.md5()
    with open(filepath, "rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


async def scan_scenario(scenario: str, target_path: Optional[str], read_level: int) -> Dict:
    """根据场景扫描文件"""
    
    scenarios = {
        "download": scan_download_folder,
        "desktop": scan_desktop,
        "duplicate": scan_duplicates,
        "large": scan_large_files,
        "project": scan_project_files,
        "temp": scan_temp_files,
    }
    
    if scenario not in scenarios:
        return {"error": f"未知场景: {scenario}"}
    
    return await scenarios[scenario](target_path, read_level)


async def scan_download_folder(target_path: Optional[str], read_level: int) -> Dict:
    """场景1: 下载文件夹清理"""
    if not target_path:
        target_path = str(Path.home() / "Downloads")
    
    files = []
    stats = {"total": 0, "by_type": {}, "total_size": 0}
    
    for root, dirs, filenames in os.walk(target_path):
        for filename in filenames:
            filepath = os.path.join(root, filename)
            try:
                stat = os.stat(filepath)
                ext = Path(filename).suffix.lower()
                
                file_info = {
                    "path": filepath,
                    "name": filename,
                    "size": stat.st_size,
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                    "ext": ext,
                }
                
                files.append(file_info)
                stats["total"] += 1
                stats["total_size"] += stat.st_size
                stats["by_type"][ext] = stats["by_type"].get(ext, 0) + 1
                
            except (OSError, PermissionError):
                continue
    
    # 分类建议
    suggestions = []
    
    # 文档类
    doc_exts = [".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"]
    docs = [f for f in files if f["ext"] in doc_exts]
    if docs:
        suggestions.append({
            "type": "move",
            "category": "文档",
            "files": docs,
            "target": str(Path.home() / "Documents" / "下载文档"),
            "count": len(docs),
        })
    
    # 图片类
    img_exts = [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".svg"]
    images = [f for f in files if f["ext"] in img_exts]
    if images:
        suggestions.append({
            "type": "move",
            "category": "图片",
            "files": images,
            "target": str(Path.home() / "Pictures" / "下载图片"),
            "count": len(images),
        })
    
    # 压缩包
    archive_exts = [".zip", ".rar", ".7z", ".tar", ".gz"]
    archives = [f for f in files if f["ext"] in archive_exts]
    if archives:
        suggestions.append({
            "type": "move",
            "category": "压缩包",
            "files": archives,
            "target": str(Path(target_path) / "压缩包"),
            "count": len(archives),
        })
    
    return {
        "scenario": "download",
        "target_path": target_path,
        "stats": stats,
        "suggestions": suggestions,
        "message": f"扫描了下载文件夹，发现 {stats['total']} 个文件，共 {stats['total_size'] / (1024**3):.2f} GB"
    }


async def scan_desktop(target_path: Optional[str], read_level: int) -> Dict:
    """场景2: 桌面整理"""
    if not target_path:
        target_path = str(Path.home() / "Desktop")

    files = []
    folders = []
    for item in os.listdir(target_path):
        filepath = os.path.join(target_path, item)
        try:
            stat = os.stat(filepath)
            info = {
                "path": filepath,
                "name": item,
                "size": stat.st_size,
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                "ext": Path(item).suffix.lower(),
            }
            if os.path.isfile(filepath):
                files.append(info)
            elif os.path.isdir(filepath):
                # 计算文件夹大小（仅顶层）
                try:
                    dir_size = sum(
                        os.path.getsize(os.path.join(filepath, f))
                        for f in os.listdir(filepath)
                        if os.path.isfile(os.path.join(filepath, f))
                    )
                    info["size"] = dir_size
                    info["ext"] = "(文件夹)"
                except (OSError, PermissionError):
                    info["ext"] = "(文件夹)"
                folders.append(info)
        except (OSError, PermissionError):
            continue

    all_items = files + folders
    archive_folder = Path.home() / "Documents" / f"桌面归档_{datetime.now().strftime('%Y-%m-%d')}"

    suggestions = []
    if files:
        suggestions.append({
            "type": "move",
            "category": "桌面文件",
            "files": files,
            "target": str(archive_folder / "文件"),
            "count": len(files),
        })
    if folders:
        suggestions.append({
            "type": "move",
            "category": "桌面文件夹",
            "files": folders,
            "target": str(archive_folder / "文件夹"),
            "count": len(folders),
        })

    return {
        "scenario": "desktop",
        "target_path": target_path,
        "stats": {"total": len(all_items), "files": len(files), "folders": len(folders)},
        "suggestions": suggestions,
        "message": f"桌面上有 {len(files)} 个文件、{len(folders)} 个文件夹，共 {len(all_items)} 项"
    }


async def scan_duplicates(target_path: Optional[str], read_level: int) -> Dict:
    """场景3: 重复文件查找（基于文件大小+内容哈希）"""
    if not target_path:
        target_path = str(Path.home())

    # 第一轮：按文件大小分组（快速筛选）
    size_map: Dict[int, List[str]] = {}
    file_count = 0

    for root, dirs, filenames in os.walk(target_path):
        if _should_skip(root):
            dirs.clear()
            continue

        for filename in filenames:
            if file_count >= MAX_SCAN_FILES:
                break
            filepath = os.path.join(root, filename)
            try:
                size = os.path.getsize(filepath)
                if size == 0:
                    continue
                size_map.setdefault(size, []).append(filepath)
                file_count += 1
            except (OSError, PermissionError):
                continue

    # 第二轮：对大小相同的文件计算哈希
    hash_map: Dict[str, List[Dict]] = {}
    for size, paths in size_map.items():
        if len(paths) < 2:
            continue
        for filepath in paths:
            try:
                fhash = _file_hash(filepath)
                key = f"{size}_{fhash}"
                file_info = {
                    "path": filepath,
                    "name": os.path.basename(filepath),
                    "size": size,
                }
                hash_map.setdefault(key, []).append(file_info)
            except (OSError, PermissionError):
                continue

    # 筛选真正的重复组
    duplicates = {k: v for k, v in hash_map.items() if len(v) > 1}

    # 将所有重复组合并为一个 suggestion，每组保留第一个，其余标记为可删除
    all_deletable = []
    groups_info = []
    for key, file_list in list(duplicates.items())[:50]:
        keep = file_list[0]
        to_delete = file_list[1:]
        all_deletable.extend(to_delete)
        groups_info.append({
            "name": keep["name"],
            "keep": keep["path"],
            "duplicates": len(to_delete),
        })

    suggestions = []
    if all_deletable:
        suggestions.append({
            "type": "delete",
            "category": f"重复文件（一键去重：每组保留1份，删除多余 {len(all_deletable)} 个）",
            "files": all_deletable,
            "count": len(all_deletable),
        })

    total_wasted = sum(f["size"] for f in all_deletable)

    return {
        "scenario": "duplicate",
        "target_path": target_path,
        "stats": {"duplicate_groups": len(duplicates), "wasted_size": total_wasted},
        "groups": groups_info[:30],
        "suggestions": suggestions,
        "message": f"发现 {len(duplicates)} 组重复文件（内容哈希），可释放 {total_wasted / (1024**2):.2f} MB"
    }


async def scan_large_files(target_path: Optional[str], read_level: int) -> Dict:
    """场景4: 大文件清理"""
    if not target_path:
        target_path = str(Path.home())
    
    threshold = 100 * 1024 * 1024  # 100MB
    large_files = []
    
    for root, dirs, filenames in os.walk(target_path):
        if _should_skip(root):
            dirs.clear()
            continue

        for filename in filenames:
            filepath = os.path.join(root, filename)
            try:
                stat = os.stat(filepath)
                if stat.st_size > threshold:
                    large_files.append({
                        "path": filepath,
                        "name": filename,
                        "size": stat.st_size,
                        "size_mb": stat.st_size / (1024**2),
                        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                        "days_old": (datetime.now() - datetime.fromtimestamp(stat.st_mtime)).days,
                    })
            except (OSError, PermissionError):
                continue
    
    # 按大小排序
    large_files.sort(key=lambda x: x["size"], reverse=True)
    
    suggestions = [{
        "type": "delete",
        "category": "大文件（请仔细确认后再删除）",
        "files": large_files[:50],
        "count": len(large_files),
        "total_size": sum(f["size"] for f in large_files),
    }]
    
    return {
        "scenario": "large",
        "target_path": target_path,
        "stats": {"count": len(large_files), "total_size": sum(f["size"] for f in large_files)},
        "suggestions": suggestions,
        "message": f"发现 {len(large_files)} 个大文件 (>100MB)，共 {sum(f['size'] for f in large_files) / (1024**3):.2f} GB"
    }


async def scan_project_files(target_path: Optional[str], read_level: int) -> Dict:
    """场景5: 项目归档"""
    if not target_path:
        target_path = str(Path.home())

    project_indicators = {"package.json", "requirements.txt", ".git", "pom.xml", "Cargo.toml", "go.mod"}
    projects = []

    for root, dirs, filenames in os.walk(target_path):
        if _should_skip(root):
            dirs.clear()
            continue

        matched = project_indicators.intersection(set(filenames) | set(dirs))
        if matched:
            try:
                # 计算项目大小（仅顶层文件）
                total_size = sum(
                    os.path.getsize(os.path.join(root, f))
                    for f in filenames
                    if not f.startswith(".")
                )
            except (OSError, PermissionError):
                total_size = 0

            projects.append({
                "path": root,
                "name": os.path.basename(root),
                "indicators": list(matched),
                "size": total_size,
            })
            # 不再递归进入已识别的项目目录
            dirs.clear()

    archive_base = Path.home() / "Documents" / "项目归档"
    suggestions = []
    if projects:
        suggestions.append({
            "type": "move",
            "category": "项目文件夹",
            "files": [{"path": p["path"], "name": p["name"]} for p in projects],
            "target": str(archive_base),
            "count": len(projects),
        })

    return {
        "scenario": "project",
        "target_path": target_path,
        "stats": {"count": len(projects)},
        "projects": projects,
        "suggestions": suggestions,
        "message": f"发现 {len(projects)} 个项目文件夹，可归档到 {archive_base}"
    }


async def scan_temp_files(target_path: Optional[str], read_level: int) -> Dict:
    """场景6: 临时文件清理"""
    if not target_path:
        target_path = str(Path.home())
    
    temp_exts = [".tmp", ".temp", ".cache", ".log", ".bak", "~"]
    temp_files = []
    
    for root, dirs, filenames in os.walk(target_path):
        if _should_skip(root):
            dirs.clear()
            continue

        for filename in filenames:
            if any(filename.endswith(ext) for ext in temp_exts):
                filepath = os.path.join(root, filename)
                try:
                    stat = os.stat(filepath)
                    temp_files.append({
                        "path": filepath,
                        "name": filename,
                        "size": stat.st_size,
                    })
                except (OSError, PermissionError):
                    continue
    
    suggestions = [{
        "type": "delete",
        "category": "临时文件",
        "files": temp_files,
        "count": len(temp_files),
        "total_size": sum(f["size"] for f in temp_files),
    }]
    
    return {
        "scenario": "temp",
        "target_path": target_path,
        "stats": {"count": len(temp_files), "total_size": sum(f["size"] for f in temp_files)},
        "suggestions": suggestions,
        "message": f"发现 {len(temp_files)} 个临时文件，共 {sum(f['size'] for f in temp_files) / (1024**2):.2f} MB"
    }
