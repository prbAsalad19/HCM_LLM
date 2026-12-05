#include "CaseGenerator.hpp"
#include "Metrics.hpp"
#include "Strategies.hpp"

#include <iomanip>
#include <iostream>
#include <memory>

using namespace hcm;

int main()
{
    GeneratorConfig config;
    config.missingRelationRate = 0.3f;
    config.constraintImportanceDrop = 0.2f;
    const uint32_t numCases = 200;

    std::vector<BenchmarkCase> cases;
    for (uint32_t i = 0; i < numCases; ++i)
    {
        cases.push_back(generateCase(config, i));
    }

    std::vector<std::unique_ptr<SelectionStrategy>> strategies;
    strategies.push_back(std::make_unique<SlidingWindowStrategy>());
    strategies.push_back(std::make_unique<AssemblerStrategy>());

    // metrics[s][c] = metrics of strategy s on case c
    std::vector<std::vector<SelectionMetrics>> metrics(strategies.size());

    std::cout << std::left << std::setw(16) << "Strategy"
              << std::setw(10) << "Recall" << std::setw(11) << "Precision"
              << std::setw(10) << "AvgTok" << std::setw(13) << "Compression"
              << "InBudget\n";

    for (size_t s = 0; s < strategies.size(); ++s)
    {
        float recall = 0, precision = 0, compression = 0, tokens = 0;
        bool inBudget = true;

        for (const BenchmarkCase& c : cases)
        {
            SelectionMetrics m = computeMetrics(c, strategies[s]->select(c));
            metrics[s].push_back(m);
            recall += m.goldRecall;
            precision += m.precision;
            compression += m.compressionRatio;
            tokens += static_cast<float>(m.tokensUsed);
            inBudget = inBudget && m.withinBudget;
        }

        float n = static_cast<float>(cases.size());
        std::cout << std::left << std::fixed << std::setprecision(2)
                  << std::setw(16) << strategies[s]->getName()
                  << std::setw(10) << recall / n << std::setw(11) << precision / n
                  << std::setw(10) << tokens / n << std::setw(13) << compression / n
                  << (inBudget ? "yes" : "NO") << "\n";
    }

    // Paired comparison on recall: strategy 1 vs strategy 0, case by case
    uint32_t wins = 0, losses = 0, ties = 0;
    for (size_t i = 0; i < cases.size(); ++i)
    {
        float a = metrics[1][i].goldRecall;
        float b = metrics[0][i].goldRecall;
        if (a > b) ++wins; else if (a < b) ++losses; else ++ties;
    }
    std::cout << "\n" << strategies[1]->getName() << " vs " << strategies[0]->getName()
              << " (recall): " << wins << " wins, " << losses << " losses, " << ties << " ties\n";
    return 0;
}