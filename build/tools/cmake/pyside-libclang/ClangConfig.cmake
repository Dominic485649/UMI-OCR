# Explicit build-only adapter for Windows LLVM packages that ship the libclang
# C API, import library and headers, but omit the upstream ClangConfig.cmake.
# This does not claim to provide Clang C++ targets or change the LLVM toolchain.
if(NOT WIN32 OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "The pinned libclang adapter is for Windows x64 only")
endif()
foreach(required UMI_LIBCLANG_ROOT UMI_LIBCLANG_VERSION UMI_LIBCLANG_DLL_SHA256 UMI_LIBCLANG_LIB_SHA256 UMI_LIBCLANG_HEADER_SHA256)
    if(NOT DEFINED ${required} OR "${${required}}" STREQUAL "")
        message(FATAL_ERROR "Missing pinned libclang input: ${required}")
    endif()
endforeach()
set(_umi_clang_dll "${UMI_LIBCLANG_ROOT}/bin/libclang.dll")
set(_umi_clang_lib "${UMI_LIBCLANG_ROOT}/lib/libclang.lib")
set(_umi_clang_header "${UMI_LIBCLANG_ROOT}/include/clang-c/Index.h")
foreach(kind dll lib header)
    string(TOUPPER "${kind}" upper)
    file(SHA256 "${_umi_clang_${kind}}" actual)
    if(NOT actual STREQUAL UMI_LIBCLANG_${upper}_SHA256)
        message(FATAL_ERROR "The pinned libclang ${kind} changed")
    endif()
endforeach()
set(LLVM_PACKAGE_VERSION "${UMI_LIBCLANG_VERSION}")
set(CLANG_INCLUDE_DIRS "${UMI_LIBCLANG_ROOT}/include")
if(NOT TARGET libclang)
    add_library(libclang SHARED IMPORTED GLOBAL)
    set_target_properties(libclang PROPERTIES
        IMPORTED_CONFIGURATIONS RELEASE
        IMPORTED_LOCATION_RELEASE "${_umi_clang_dll}"
        IMPORTED_IMPLIB_RELEASE "${_umi_clang_lib}"
        INTERFACE_INCLUDE_DIRECTORIES "${CLANG_INCLUDE_DIRS}")
endif()
set(Clang_FOUND TRUE)
