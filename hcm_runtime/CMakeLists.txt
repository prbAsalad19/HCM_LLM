cmake_minimum_required(VERSION 3.20)
project(hcm_runtime VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

add_library(hcm_core STATIC
    context_assembler/core/ContextStore.cpp
)

target_include_directories(hcm_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/context_assembler)

add_library(hcm_assembler STATIC
    context_assembler/ContextAssembler.cpp
)

target_include_directories(hcm_assembler PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/context_assembler)
target_link_libraries(hcm_assembler PUBLIC hcm_core)

add_library(hcm_benchmark STATIC
    benchmark/Metrics.cpp
    benchmark/Strategies.cpp
    benchmark/CaseGenerator.cpp
)
target_include_directories(hcm_benchmark PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/benchmark)
target_link_libraries(hcm_benchmark PUBLIC hcm_core hcm_assembler)

add_executable(hcm_bench benchmark/BenchmarkMain.cpp)
target_link_libraries(hcm_bench PRIVATE hcm_benchmark)

add_executable(hcm_runtime
    main.cpp
)

target_link_libraries(hcm_runtime PRIVATE hcm_core hcm_assembler)