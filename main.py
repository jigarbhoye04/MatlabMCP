import sys
import json
import asyncio
import logging
import numpy as np
from typing import Any, Dict, List 
import tempfile 
import os
import io

# MCP specific imports
from mcp.server.fastmcp import FastMCP
import mcp.types as types
from tool_output import DEFAULT_MAX_ELEMENTS, DEFAULT_MAX_OUTPUT_CHARS, bound_array, bound_text


logging.basicConfig(
    level=logging.INFO, # Set to DEBUG for more verbose output
    stream=sys.stderr,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("MatlabMCP")

import matlab.engine
mcp = FastMCP("MatlabMCP") 

# --- MATLAB Engine Connection ---
logger.info("Finding shared MATLAB sessions...")
names = matlab.engine.find_matlab()
logger.info(f"Found sessions: {names}")

eng = None
if not names:
    logger.error("No shared MATLAB sessions found. This server requires a shared MATLAB session.")
    logger.error("Please start MATLAB and run 'matlab.engine.shareEngine' in its Command Window.")
    sys.exit(1) # Exit if no MATLAB found
else:
    session_name = names[0]
    logger.info(f"Attempting to connect to MATLAB session: {session_name}")
    try:
        eng = matlab.engine.connect_matlab(session_name)
        logger.info(f"Successfully connected to shared MATLAB session: {session_name}")
    except matlab.engine.EngineError as e:
        logger.error(f"Error connecting to MATLAB session '{session_name}': {e}", exc_info=True)
        sys.exit(1) # Exit if connection fails
    except Exception as e: # Catch any other unexpected connection error
        logger.error(f"An unexpected error occurred while trying to connect to MATLAB: {e}", exc_info=True)
        sys.exit(1)

if eng is None: # Should not be reached if sys.exit(1) was hit, but as a safeguard
    logger.critical("MATLAB engine 'eng' is None after connection attempt. Exiting.")
    sys.exit(1)

# --- Helper Function ---
def matlab_to_python(data: Any, max_elements: int = DEFAULT_MAX_ELEMENTS) -> Dict[str, Any]:
    """
    Converts common MATLAB data types returned by the engine into a JSON-serializable result.
    Values with more than max_elements elements (or characters) are returned as a prefix in
    MATLAB linear-index order with "truncated", "size", and "numel" metadata.
    """
    if isinstance(data, (int, float, bool, type(None))):
        return {"value": data}
    elif isinstance(data, (matlab.double, matlab.logical)):
        return bound_array(np.array(data), max_elements)
    elif isinstance(data, (str, matlab.char)):
        text = str(data)
    else:
        logger.warning(f"Unsupported MATLAB type encountered for conversion: {type(data)}. Attempting string representation.")
        try:
            text = str(data)
        except Exception as e_str_conv:
            logger.error(f"Could not convert type {type(data)} to string: {e_str_conv}")
            return {"value": f"Unserializable MATLAB Type: {type(data)}"}
    if len(text) <= max_elements:
        return {"value": text}
    return {"value": text[:max_elements], "truncated": True, "numel": len(text)}
    # --- TODO: Add more MATLAB types like structs, cell arrays, tables ---

# --- Tool Definitions ---
@mcp.tool()
async def runMatlabCode(code: str, max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS) -> Dict[str, Any]:
    """
    Runs arbitrary MATLAB code once in the shared MATLAB session and returns its Command Window output.
    WARNING: Executing arbitrary code can be a security risk.

    Args:
        code: The MATLAB code string to execute.
        max_output_chars: Maximum characters of output to return; longer output keeps its beginning and end.

    Returns:
        A dictionary with:
        - "status": "success" or "error"
        - "output": Captured Command Window output, including output printed before an error.
        - "output_truncated": True when output exceeded max_output_chars.
        - "error_type": (on error) The type of Python exception.
        - "stage": (on error) The stage of execution where the error occurred.
        - "message": (on error) A detailed error message.
    """
    logger.info(f"runMatlabCode request: {code[:150]}...") # Log a bit more of the code

    if not eng: # Should be caught at startup, but good check
        logger.error("runMatlabCode: MATLAB engine not available.")
        return {"status": "error", "error_type": "RuntimeError", "message": "MATLAB engine not available."}
    if max_output_chars < 1:
        return {"status": "error", "error_type": "ValueError", "message": "max_output_chars must be at least 1."}

    def output_fields(stdout: io.StringIO, stderr: io.StringIO) -> Dict[str, Any]:
        bounded = bound_text(stdout.getvalue() + stderr.getvalue(), max_output_chars)
        return {"output": bounded["text"], "output_truncated": bounded["truncated"]}

    temp_file_path = None
    # Pass explicit streams: by default the engine writes to this process's stdout, which is the MCP stdio channel.
    stdout, stderr = io.StringIO(), io.StringIO()
    try:
        # A temporary .m file supports multi-line scripts and local functions.
        with tempfile.NamedTemporaryFile(mode="w", suffix=".m", delete=False, encoding='utf-8') as tmp:
            tmp.write(code)
            temp_file_path = tmp.name
        logger.debug(f"Running code via temporary file: {temp_file_path}")
        await asyncio.to_thread(eng.run, temp_file_path, nargout=0, stdout=stdout, stderr=stderr)
        logger.info(f"Code executed successfully using temporary file: {temp_file_path}")
        return {"status": "success", **output_fields(stdout, stderr)}

    except matlab.engine.MatlabExecutionError as e_run:
        # Do not retry: the code may already have changed MATLAB state before failing.
        logger.warning(f"MATLAB code execution failed: {e_run}")
        return {
            "status": "error", "error_type": "MatlabExecutionError", "stage": "run",
            "message": f"MATLAB execution failed: {str(e_run)}", **output_fields(stdout, stderr)
        }
    except matlab.engine.EngineError as e_eng: # Errors related to engine communication
        logger.error(f"MATLAB Engine communication error in runMatlabCode: {e_eng}", exc_info=True)
        return {"status": "error", "error_type": "EngineError", "message": f"MATLAB Engine error: {str(e_eng)}"}
    except IOError as e_io: # Catch errors related to temp file I/O
        logger.error(f"IOError during temporary file operation for runMatlabCode: {e_io}", exc_info=True)
        return {"status": "error", "error_type": "IOError", "message": f"File operation error: {str(e_io)}"}
    except Exception as e_outer: # Catch-all for other unexpected errors
        logger.error(f"Unexpected error in runMatlabCode: {e_outer}", exc_info=True)
        return {"status": "error", "error_type": e_outer.__class__.__name__, "message": f"An unexpected error occurred: {str(e_outer)}"}
    finally:
        # --- Cleanup: Ensure temporary file is deleted ---
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.remove(temp_file_path)
                logger.debug(f"Cleaned up temporary file: {temp_file_path}")
            except OSError as e_cleanup:
                logger.warning(f"Could not clean up temporary file {temp_file_path}: {e_cleanup}")


@mcp.tool()
async def getVariable(variable_name: str, max_elements: int = DEFAULT_MAX_ELEMENTS) -> Dict[str, Any]:


    """
    Gets the value of a variable from the MATLAB workspace.

    Args:
        variable_name: The name of the variable to retrieve.
        max_elements: Maximum elements (or characters) to return; larger values return a prefix.

    Returns:
        A dictionary with:
        - "status": "success" or "error"
        - "variable": (on success) The name of the variable.
        - "value": (on success) The JSON-serializable value, or its first max_elements elements in MATLAB linear-index order.
        - "truncated", "size", "numel": (on success, only when truncated) Metadata describing the full value.
        - "error_type": (on error) The type of Python exception.
        - "message": (on error) A detailed error message.
    """



    logger.info(f"getVariable request for: '{variable_name}'")

    if not eng: # Should be caught at startup
        logger.error("getVariable: MATLAB engine not available.")
        return {"status": "error", "error_type": "RuntimeError", "message": "MATLAB engine not available."}
    if not variable_name or not isinstance(variable_name, str): # Basic input validation
        logger.warning(f"getVariable: Invalid variable_name provided: {variable_name}")
        return {"status": "error", "error_type": "ValueError", "message": "Invalid variable_name: must be a non-empty string."}
    if max_elements < 1:
        return {"status": "error", "error_type": "ValueError", "message": "max_elements must be at least 1."}

    try:
        # Synchronous part for asyncio.to_thread
        def get_var_from_matlab_sync():
            # Check if variable exists directly in the workspace
            if variable_name not in eng.workspace:
                raise KeyError(f"Variable '{variable_name}' not found in MATLAB workspace.")
            return eng.workspace[variable_name]

        matlab_value = await asyncio.to_thread(get_var_from_matlab_sync)
        result = matlab_to_python(matlab_value, max_elements)
        python_value = result["value"]

        # Test JSON serialization of the converted value
        try:
            json.dumps({"test_value": python_value}) # Wrapped in a dict for a robust test
            logger.info(f"Successfully retrieved and converted variable '{variable_name}'.")
            return {"status": "success", "variable": variable_name, **result}
        except TypeError as json_err:
            logger.error(f"Serialization Error: Failed to serialize MATLAB value for '{variable_name}' (type: {type(matlab_value)}, py_type: {type(python_value)}) after conversion: {json_err}", exc_info=True)
            return {
                "status": "error", "error_type": "TypeError",
                "message": f"Value for variable '{variable_name}' could not be JSON serialized after conversion. Original MATLAB type: {type(matlab_value)}"
            }

    except KeyError as ke: # Variable not found
        logger.warning(f"getVariable: {ke}")
        return {"status": "error", "error_type": "KeyError", "message": str(ke)}
    except matlab.engine.EngineError as e_eng:
        logger.error(f"MATLAB Engine error during getVariable for '{variable_name}': {e_eng}", exc_info=True)
        return {"status": "error", "error_type": "EngineError", "message": f"MATLAB Engine error: {str(e_eng)}"}
    except Exception as e:
        logger.error(f"Unexpected error in getVariable for '{variable_name}': {e}", exc_info=True)
        return {"status": "error", "error_type": e.__class__.__name__, "message": f"An unexpected error occurred: {str(e)}"}


if __name__ == "__main__":
    logger.info("Starting MATLAB MCP server...")
    # mcp.run() blocks until shutdown
    mcp.run(transport='stdio')
    # This line will only execute AFTER the server has stopped.
    logger.info("MATLAB MCP Server has shut down.")