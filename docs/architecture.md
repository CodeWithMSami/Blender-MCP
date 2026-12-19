# Architecture

## System boundary

Blender MCP is a local, two-process integration. The MCP host (Codex in the documented setup) starts the Python MCP server over standard input/output. The Blender add-on runs inside Blender and listens on a loopback TCP socket. The MCP server translates typed MCP tool calls into a small JSON Lines protocol understood by the add-on.

```mermaid
flowchart LR
    H[MCP host / Codex] <-->|MCP over stdio| S[Python MCP server]
    S <-->|JSON Lines over TCP\n127.0.0.1:9876| A[Blender add-on listener]
    A --> Q[Main-thread job queue]
    Q --> B[Blender data API]
    S -->|Background/file tools| C[Background Blender process]
    C --> D[Open .blend file and run temporary script]
    D --> S
```

## Components

| Component | Location | Responsibility |
| --- | --- | --- |
| MCP tool definitions | `src/blender_mcp/tools/` | Defines 81 typed capability tools and registers the stdio server. |
| Socket client | `src/blender_mcp/bridge.py` | Sends one request per TCP connection, validates response IDs, and translates transport errors. |
| Background Blender runner | `src/blender_mcp/background.py` | Validates `.blend` paths, launches Blender without a shell, bounds output, enforces a timeout, and returns structured results. |
| Blender extension/add-on | `addon/blender_mcp_bridge/__init__.py` | Listens on loopback, queues work for Blender's main thread, manages settings and listener lifecycle. |
| Add-on manifest | `addon/blender_mcp_bridge/blender_manifest.toml` | Packages the add-on as a Blender 4.2+ extension. |
| Add-on packager | `scripts/build_addons.py` | Produces a legacy add-on ZIP for Blender 3.x and an extension ZIP for Blender 4.2+. |

## Request lifecycle

1. The MCP host starts `blender-mcp` and communicates with it using MCP over stdio.
2. A tool handler validates its typed inputs and calls `bridge.request` with a method name and parameters.
3. The socket client connects to `127.0.0.1:9876`, sends one newline-terminated JSON request, then waits for one newline-terminated response.
4. Blender's listener thread parses the request and puts a job into a thread-safe queue. It does not call `bpy` from that worker thread.
5. A persistent `bpy.app.timers` callback drains the queue on Blender's main thread and invokes the allow-listed handler.
6. The response is sent to the MCP process, which returns it to the host.

Rendering tools use the same background process path as background/file tools, but execute a fixed allow-listed script rather than user-supplied Python. They write a temporary PNG beside the destination, protect existing files unless overwrite is explicitly requested, and publish the final file only after Blender succeeds. Temporary render settings are process-local and never saved to the `.blend` file.

Background tools take a separate path: the MCP server resolves a Blender executable and starts it with `--background`, `--factory-startup`, `--disable-autoexec`, the selected `.blend` file, and a temporary runner script. Factory startup prevents the user's enabled add-ons from loading in the isolated child process. A read-only summary runs a fixed script. Arbitrary background Python requires the shared **Allow background Python** setting, which defaults off. The child process does not save the file automatically; it is killed if cancelled or if its configured timeout expires.

This split keeps Blender data access on the main thread while allowing socket I/O to wait independently. Blender must remain open and the add-on must remain enabled for tool calls to succeed.

## Transports

- Host to MCP server: MCP stdio transport. The host owns the process lifecycle.
- MCP server to Blender: one-request-per-connection JSON Lines over TCP, bound to `127.0.0.1` port `9876` by default.
- The socket transport is an internal project protocol; it is not an MCP transport and is not intended for direct remote use.
- Background/file tools bypass the add-on socket and run a separate Blender process on the local machine.

## Runtime state

The add-on keeps transient lifecycle state in module globals (`STATE`, listener socket/thread, stopping event, and job queue). User preferences are loaded from and saved to a JSON file in Blender's config directory. The manager timer starts the listener when requested and retries unexpected exits when keep-alive is enabled. Closing the sidebar only closes the UI panel; it does not stop the listener.
