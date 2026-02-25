"""
安全的命令执行器（支持撤回）
"""
import os
import json
import shutil
import logging
from pathlib import Path
from typing import Dict, List
from datetime import datetime
import subprocess

logger = logging.getLogger(__name__)

ALLOWED_COMMANDS = {
    "move": ["mv", "move"],
    "copy": ["cp", "copy"],
    "delete": ["rm", "del"],
    "mkdir": ["mkdir"],
}

PROTECTED_PATHS = [
    Path(os.environ.get("SYSTEMROOT", "C:\\Windows")),
    Path(os.environ.get("PROGRAMFILES", "C:\\Program Files")),
    Path(os.environ.get("PROGRAMFILES(X86)", "C:\\Program Files (x86)")),
]

# 操作历史，用于撤回（只保留最近一次）
_last_operation = None


def _validate_path(filepath: str) -> bool:
    try:
        resolved = Path(filepath).resolve()
        for protected in PROTECTED_PATHS:
            if resolved == protected or protected in resolved.parents:
                return False
        return True
    except (OSError, ValueError):
        return False


async def execute_plan(task: Dict) -> Dict:
    """执行清理计划"""
    global _last_operation

    results = {
        "task_id": task.get("task_id"),
        "scenario": task.get("scenario"),
        "executed": [],
        "failed": [],
        "summary": "",
    }

    # 记录本次操作用于撤回
    undo_log = []

    suggestions = task.get("suggestions", [])

    for suggestion in suggestions:
        action_type = suggestion.get("type")

        try:
            if action_type == "move":
                result = await execute_move(suggestion, undo_log)
                results["executed"].append(result)
            elif action_type == "delete":
                result = await execute_delete(suggestion, undo_log)
                results["executed"].append(result)
            elif action_type == "review":
                results["executed"].append({
                    "action": "review",
                    "message": "大文件列表已生成，请手动处理"
                })
        except (OSError, PermissionError, FileNotFoundError) as e:
            logger.warning("执行失败: action=%s, error=%s", action_type, e)
            results["failed"].append({"action": action_type, "error": str(e)})

    total_executed = len(results["executed"])
    total_failed = len(results["failed"])
    results["summary"] = f"执行完成：成功 {total_executed} 项，失败 {total_failed} 项"

    # 保存撤回记录
    if undo_log:
        _last_operation = {
            "task_id": task.get("task_id"),
            "time": datetime.now().isoformat(),
            "actions": undo_log,
        }
        results["can_undo"] = True

    return results


async def undo_last() -> Dict:
    """撤回最近一次操作"""
    global _last_operation

    if not _last_operation:
        return {"error": "没有可撤回的操作"}

    actions = _last_operation["actions"]
    restored = 0
    failed = 0

    for entry in reversed(actions):
        try:
            if entry["op"] == "move":
                # 移回原位
                shutil.move(entry["dest"], entry["source"])
                restored += 1
            elif entry["op"] == "delete":
                # 从备份恢复
                if entry.get("backup") and os.path.exists(entry["backup"]):
                    shutil.move(entry["backup"], entry["source"])
                    restored += 1
                else:
                    failed += 1
        except (OSError, PermissionError) as e:
            logger.warning("撤回失败: %s, %s", entry, e)
            failed += 1

    result = {
        "restored": restored,
        "failed": failed,
        "summary": f"撤回完成：恢复 {restored} 项，失败 {failed} 项",
    }
    _last_operation = None
    return result


def get_undo_info() -> Dict:
    """获取可撤回操作的信息"""
    if not _last_operation:
        return {"can_undo": False}
    return {
        "can_undo": True,
        "task_id": _last_operation["task_id"],
        "time": _last_operation["time"],
        "action_count": len(_last_operation["actions"]),
    }


async def execute_move(suggestion: Dict, undo_log: list) -> Dict:
    files = suggestion.get("files", [])
    target = suggestion.get("target")

    if not _validate_path(target):
        return {"action": "move", "error": f"目标路径不安全: {target}"}

    Path(target).mkdir(parents=True, exist_ok=True)

    moved_count = 0
    for file_info in files:
        source = file_info["path"]
        dest = os.path.join(target, file_info["name"])

        if not _validate_path(source):
            continue

        try:
            shutil.move(source, dest)
            undo_log.append({"op": "move", "source": source, "dest": dest})
            moved_count += 1
        except (OSError, PermissionError) as e:
            logger.warning("移动失败: %s -> %s, %s", source, dest, e)

    return {
        "action": "move",
        "category": suggestion.get("category"),
        "moved": moved_count,
        "total": len(files),
        "target": target,
    }


async def execute_delete(suggestion: Dict, undo_log: list) -> Dict:
    files = suggestion.get("files", [])

    # 创建备份目录
    backup_dir = Path.home() / ".file-cleaner-ai" / "trash" / datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir.mkdir(parents=True, exist_ok=True)

    deleted_count = 0
    deleted_size = 0

    for file_info in files:
        filepath = file_info["path"]

        if not _validate_path(filepath):
            continue

        try:
            size = file_info.get("size", 0)
            # 先备份到回收目录，再从原位删除
            backup_path = str(backup_dir / os.path.basename(filepath))
            # 处理同名文件
            if os.path.exists(backup_path):
                name, ext = os.path.splitext(os.path.basename(filepath))
                backup_path = str(backup_dir / f"{name}_{deleted_count}{ext}")
            shutil.copy2(filepath, backup_path)
            os.remove(filepath)
            undo_log.append({"op": "delete", "source": filepath, "backup": backup_path})
            deleted_count += 1
            deleted_size += size
        except (OSError, PermissionError) as e:
            logger.warning("删除失败: %s, %s", filepath, e)

    return {
        "action": "delete",
        "category": suggestion.get("category"),
        "deleted": deleted_count,
        "total": len(files),
        "freed_space_mb": deleted_size / (1024 ** 2),
    }


async def execute_custom_command(command: str, dry_run: bool = True) -> Dict:
    parts = command.split()
    if not parts:
        return {"error": "空命令"}

    cmd = parts[0]
    allowed = any(cmd in cmds for cmds in ALLOWED_COMMANDS.values())
    if not allowed:
        return {"error": f"命令 '{cmd}' 不在白名单中"}

    for arg in parts[1:]:
        if os.path.sep in arg or "/" in arg:
            if not _validate_path(arg):
                return {"error": f"路径参数不安全: {arg}"}

    if dry_run:
        return {"dry_run": True, "command": command, "message": "预览模式，未实际执行"}

    try:
        result = subprocess.run(parts, shell=False, capture_output=True, text=True, timeout=30)
        return {"success": result.returncode == 0, "stdout": result.stdout, "stderr": result.stderr}
    except subprocess.TimeoutExpired:
        return {"error": "命令执行超时（30秒）"}
    except FileNotFoundError:
        return {"error": f"命令未找到: {cmd}"}
    except OSError as e:
        return {"error": str(e)}
