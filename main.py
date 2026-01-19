import asyncio
from pathlib import Path
from typing import Optional

from mcp import stdio_server, Tool
from mcp.server import Server
from mcp.types import TextContent

server = Server("file-mcp-server")

ENCODING = "utf-8"
MODE_OVERRIDE = "override"
MODE_APPEND = "append"
VALID_MODES = [MODE_OVERRIDE, MODE_APPEND]

PATH_PROPERTY = {
    "type": "string",
    "description": "Absolute or relative path to the file",
}


def create_error_response(message: str) -> list[TextContent]:
    return [TextContent(type="text", text=f"Error: {message}")]


def create_success_response(message: str) -> list[TextContent]:
    return [TextContent(type="text", text=message)]


def validate_and_resolve_path(path: Optional[str]) -> tuple[Optional[Path], Optional[list[TextContent]]]:
    if not path:
        return None, create_error_response("path argument is required")

    if ".." in Path(path).parts:
        return None, create_error_response("Path traversal not allowed")

    try:
        file_path = Path(path).resolve()
        return file_path, None
    except (OSError, RuntimeError) as e:
        return None, create_error_response(f"Invalid path - {e}")


def validate_file_exists(file_path: Path) -> Optional[list[TextContent]]:
    if not file_path.exists():
        return create_error_response(f"File does not exist: {file_path}")

    if not file_path.is_file():
        return create_error_response(f"Path is not a file: {file_path}")

    return None


def read_file_content(file_path: Path) -> tuple[Optional[str], Optional[list[TextContent]]]:
    try:
        content = file_path.read_text(encoding=ENCODING)
        return content, None
    except Exception as e:
        return None, create_error_response(f"reading file: {e}")


@server.list_tools()
async def list_tools():
    return [
        Tool(
            name="read_file",
            description="Reads and returns the contents of a text file from the filesystem",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": PATH_PROPERTY
                },
                "required": ["path"]
            }
        ),
        Tool(
            name="write_file",
            description="Writes content to a text file in the filesystem",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": PATH_PROPERTY,
                    "content": {
                        "type": "string",
                        "description": "Content to write to the file",
                    },
                    "mode": {
                        "type": "string",
                        "description": f"Write mode: '{MODE_OVERRIDE}' to replace file content (default), '{MODE_APPEND}' to add to the end of file",
                        "enum": VALID_MODES,
                        "default": MODE_OVERRIDE
                    }
                },
                "required": ["path", "content"]
            }
        ),
        Tool(
            name="update_file",
            description="Updates content in an existing file by finding and replacing text",
            inputSchema={
                "type": "object",
                "properties": {
                    "path": PATH_PROPERTY,
                    "old_string": {
                        "type": "string",
                        "description": "The text to find and replace in the file",
                    },
                    "new_string": {
                        "type": "string",
                        "description": "The text to replace it with",
                    }
                },
                "required": ["path", "old_string", "new_string"]
            }
        )
    ]


async def handle_read_file(arguments: dict):
    file_path, error = validate_and_resolve_path(arguments.get("path"))
    if error:
        return error

    error = validate_file_exists(file_path)
    if error:
        return error

    content, error = read_file_content(file_path)
    if error:
        return error

    return [TextContent(type="text", text=content)]


async def handle_write_file(arguments: dict):
    content = arguments.get("content")
    mode = arguments.get("mode", MODE_OVERRIDE)

    if content is None:
        return create_error_response("content argument is required")

    if mode not in VALID_MODES:
        return create_error_response(f"mode must be one of {VALID_MODES}")

    file_path, error = validate_and_resolve_path(arguments.get("path"))
    if error:
        return error

    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)

        if mode == MODE_APPEND:
            with open(file_path, 'a', encoding=ENCODING) as f:
                f.write(content)
            return create_success_response(f"Successfully appended to file: {file_path}")
        else:
            file_path.write_text(content, encoding=ENCODING)
            return create_success_response(f"Successfully wrote to file: {file_path}")
    except Exception as e:
        return create_error_response(f"writing file: {e}")


async def handle_update_file(arguments: dict):
    old_string = arguments.get("old_string")
    new_string = arguments.get("new_string")

    if old_string is None:
        return create_error_response("old_string argument is required")

    if new_string is None:
        return create_error_response("new_string argument is required")

    file_path, error = validate_and_resolve_path(arguments.get("path"))
    if error:
        return error

    error = validate_file_exists(file_path)
    if error:
        return error

    content, error = read_file_content(file_path)
    if error:
        return error

    if old_string not in content:
        return create_error_response(f"String to replace not found in file: {file_path}")

    try:
        updated_content = content.replace(old_string, new_string)
        file_path.write_text(updated_content, encoding=ENCODING)

        count = content.count(old_string)
        return create_success_response(f"Successfully updated file: {file_path}. Replaced {count} occurrence(s).")
    except Exception as e:
        return create_error_response(f"updating file: {e}")


TOOL_HANDLERS = {
    "read_file": handle_read_file,
    "write_file": handle_write_file,
    "update_file": handle_update_file,
}


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    handler = TOOL_HANDLERS.get(name)
    if handler:
        return await handler(arguments)
    return create_error_response(f"Unknown tool: {name}")


async def main():
    options = server.create_initialization_options()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            options
        )


if __name__ == "__main__":
    asyncio.run(main())
