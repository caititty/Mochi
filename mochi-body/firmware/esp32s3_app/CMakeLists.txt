cmake_minimum_required(VERSION 3.16)

# Include existing Mochi Body portable C++17 policy component (zero header duplication)
set(EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/../body")

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(mochi_body_esp32s3)
