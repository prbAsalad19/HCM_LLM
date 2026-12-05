#include "Strategies.hpp"
#include "ContextAssembler.hpp"

#include <algorithm>

namespace hcm
{

std::vector<const MessageNode*> SlidingWindowStrategy::select(const BenchmarkCase& benchCase) const
{
    std::vector<const MessageNode*> all;
    for (const auto& [id, node] : benchCase.store.getAllMessages())
    {
        all.push_back(&node);
    }

    // Newest first; id breaks ties so the order is deterministic
    std::sort(all.begin(), all.end(), [](const MessageNode* a, const MessageNode* b)
    {
        if (a->turnIndex != b->turnIndex) return a->turnIndex > b->turnIndex;
        return a->id.value > b->id.value;
    });

    std::vector<const MessageNode*> result;
    uint32_t used = 0;
    for (const MessageNode* node : all)
    {
        // A real window is contiguous: stop at the first message that does not fit
        if (used + node->tokenCount > benchCase.tokenBudget) break;
        used += node->tokenCount;
        result.push_back(node);
    }

    std::reverse(result.begin(), result.end());
    return result;
}

std::vector<const MessageNode*> AssemblerStrategy::select(const BenchmarkCase& benchCase) const
{
    AssemblerConfig config;
    config.tokenBudget = benchCase.tokenBudget;

    ContextAssembler assembler(config);
    return assembler.assemble(benchCase.store, benchCase.activeTopics, benchCase.relevance).selectedMessages;
}

}