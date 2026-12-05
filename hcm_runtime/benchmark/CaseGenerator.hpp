#pragma once

#include "BenchmarkCase.hpp"

#include <cstdint>

namespace hcm
{

struct GeneratorConfig
{
    uint64_t seed = 1;
    uint32_t numTurns = 40;
    uint32_t numTopics = 3;
    uint32_t numConstraints = 2;   // early constraints, each with a later dependent decision
    float budgetFraction = 0.25f;  // budget as a fraction of the whole conversation
    float scoreNoise = 0.4f;      // +/- noise applied to all hand-made scores
    float missingRelationRate = 0.0f;       // probability a decision loses its DependsOn link
    float constraintImportanceDrop = 0.0f;  // subtracted from constraint importance
};

BenchmarkCase generateCase(const GeneratorConfig& config, uint32_t caseId);

}