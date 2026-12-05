#pragma once

#include "BenchmarkCase.hpp"

#include <cstdint>
#include <vector>

namespace hcm
{

struct SelectionMetrics
{
    float goldRecall = 0.0f;        // required messages kept / required messages
    float precision = 0.0f;         // selected messages that were required / selected
    uint32_t tokensUsed = 0;
    uint32_t totalTokens = 0;       // tokens of the whole conversation
    float compressionRatio = 0.0f;  // 1 - tokensUsed / totalTokens
    uint32_t selectedCount = 0;
    bool withinBudget = true;       // sanity check on the strategy itself
};

// Strategy-agnostic: only needs the case and the messages a strategy selected.
SelectionMetrics computeMetrics(const BenchmarkCase& benchCase,
                                const std::vector<const MessageNode*>& selected);

}