cmake_minimum_required(VERSION 3.22)
project(hororgame LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(hororgame SHARED
    src/engine.cpp
    src/gltf_model.cpp
)

target_include_directories(hororgame PRIVATE
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_SOURCE_DIR}/third_party
)

target_compile_options(hororgame PRIVATE
    -O2 -Wall -Wno-unused-function
)

target_link_libraries(hororgame
    GLESv3
    EGL
    android
    log
    m
)
