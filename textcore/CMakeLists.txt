 cmake_minimum_required(VERSION 3.24)

 project(textcore_project LANGUAGES CXX) #название и язык

 set(CMAKE_CXX_STANDARD 17)
 set(CMAKE_CXX_STANDARD_REQUIRED ON)
 set(CMAKE_CXX_EXTENSIONS OFF) 

 if(MSVC)
    add_compile_options(/utf-8)
endif()

add_library(textcore_lib STATIC textcore.cpp)

target_include_directories(textcore_lib PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}) #поиск пути

set_target_properties(textcore_lib PROPERTIES POSITION_INDEPENDENT_CODE ON) #динамический модуль библиотеки 

include(CTest) #система запуска тестов
if(BUILD_TESTING)
    include(FetchContent)
    FetchContent_Declare(googletest URL https://github.com/google/googletest/archive/refs/tags/v1.17.0.zip DOWNLOAD_EXTRACT_TIMESTAMP TRUE)
    set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(googletest)
    add_executable(test_textcore tests/test_textcore.cpp) #программа тестирования 
    target_link_libraries(test_textcore PRIVATE textcore_lib GTest::gtest_main) 
    include(GoogleTest)
    gtest_discover_tests(test_textcore)
endif()

option(BUILD_PYTHON_MODULE "Build Python module" OFF)

if(BUILD_PYTHON_MODULE)
    find_package(Python COMPONENTS Interpreter Development.Module REQUIRED)
    find_package(pybind11 CONFIG REQUIRED)
    pybind11_add_module(textcore bindings.cpp)
    target_link_libraries(textcore PRIVATE textcore_lib)
endif()
