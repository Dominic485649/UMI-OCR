cmake_minimum_required(VERSION 3.21)
project(UmiOCRWindowsMLWorker LANGUAGES CXX)

if(NOT WIN32 OR NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8 OR
   NOT CMAKE_GENERATOR_PLATFORM MATCHES "^(x64|X64)$")
    message(FATAL_ERROR "The Windows ML worker requires the MSVC Windows x64 toolchain")
endif()
if(NOT IS_ABSOLUTE "${WINML_SDK}")
    message(FATAL_ERROR "Provide the verified local Windows ML SDK directory as WINML_SDK")
endif()
find_package(microsoft.windows.ai.machinelearning CONFIG REQUIRED
    PATHS "${WINML_SDK}/build/cmake" NO_DEFAULT_PATH)
if(NOT WINML_VERSION STREQUAL "2.5.96" OR NOT EXISTS "${WINML_DIRECTML_DLL}")
    message(FATAL_ERROR "Windows ML SDK version or built-in DirectML DLL does not match the lock")
endif()

add_executable(UmiOCR-WindowsMLWorker worker_main.cpp)
target_compile_features(UmiOCR-WindowsMLWorker PRIVATE cxx_std_20)
set_target_properties(UmiOCR-WindowsMLWorker PROPERTIES
    CXX_EXTENSIONS OFF
    MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
target_compile_definitions(UmiOCR-WindowsMLWorker PRIVATE WIN32_LEAN_AND_MEAN NOMINMAX UNICODE _UNICODE)
target_compile_options(UmiOCR-WindowsMLWorker PRIVATE /utf-8 /W4 /permissive-)
target_link_libraries(UmiOCR-WindowsMLWorker PRIVATE WindowsML::Api WindowsML::OnnxRuntime dxgi d3d12 windowsapp)
set(worker_manifest "${CMAKE_CURRENT_SOURCE_DIR}/worker.manifest")
target_link_options(UmiOCR-WindowsMLWorker PRIVATE /INCREMENTAL:NO /DEPENDENTLOADFLAG:0xA00 /MANIFEST:EMBED "/MANIFESTINPUT:${worker_manifest}")
set_property(TARGET UmiOCR-WindowsMLWorker APPEND PROPERTY LINK_DEPENDS "${worker_manifest}")

add_custom_command(TARGET UmiOCR-WindowsMLWorker POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
        $<TARGET_RUNTIME_DLLS:UmiOCR-WindowsMLWorker> "${WINML_DIRECTML_DLL}"
        $<TARGET_FILE_DIR:UmiOCR-WindowsMLWorker>
    COMMAND_EXPAND_LISTS VERBATIM)
