#include "Metrics.hpp"

namespace hcm
{

SelectionMetrics computeMetrics(const BenchmarkCase& benchCase,
                                const std::vector<const MessageNode*>& selected)
{
    SelectionMetrics m;
    m.selectedCount = static_cast<uint32_t>(selected.size());

    uint32_t goldHits = 0;
    for (const MessageNode* node : selected)
    {
        m.tokensUsed += node->tokenCount;
        if (benchCase.goldSet.count(node->id))
        {
            ++goldHits;
        }
    }

    for (const auto& [id, node] : benchCase.store.getAllMessages())
    {
        m.totalTokens += node.tokenCount;
    }

    // Edge cases are fixed explicitly so results stay deterministic
    m.goldRecall = benchCase.goldSet.empty()
        ? 1.0f
        : static_cast<float>(goldHits) / static_cast<float>(benchCase.goldSet.size());

    m.precision = selected.empty()
        ? 0.0f
        : static_cast<float>(goldHits) / static_cast<float>(selected.size());

    m.compressionRatio = (m.totalTokens > 0)
        ? 1.0f - static_cast<float>(m.tokensUsed) / static_cast<float>(m.totalTokens)
        : 0.0f;

    m.withinBudget = (m.tokensUsed <= benchCase.tokenBudget);
    return m;
}

}