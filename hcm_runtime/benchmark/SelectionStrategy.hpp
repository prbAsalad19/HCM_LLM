#pragma once

#include "BenchmarkCase.hpp"

#include <string>
#include <vector>

namespace hcm
{

// Common interface: every strategy takes a case and returns the messages it keeps
class SelectionStrategy
{
public:
    virtual ~SelectionStrategy() = default;
    virtual std::string getName() const = 0;
    virtual std::vector<const MessageNode*> select(const BenchmarkCase& benchCase) const = 0;
};

}