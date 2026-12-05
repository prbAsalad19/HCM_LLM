#pragma once

#include "SelectionStrategy.hpp"

namespace hcm
{

// Keeps the most recent contiguous messages that fit the budget
class SlidingWindowStrategy : public SelectionStrategy
{
public:
    std::string getName() const override { return "SlidingWindow"; }
    std::vector<const MessageNode*> select(const BenchmarkCase& benchCase) const override;
};

// Wraps the HCM ContextAssembler
class AssemblerStrategy : public SelectionStrategy
{
public:
    std::string getName() const override { return "HCMAssembler"; }
    std::vector<const MessageNode*> select(const BenchmarkCase& benchCase) const override;
};

}