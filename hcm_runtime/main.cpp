#include "context_assembler/ContextAssembler.hpp"
#include "context_assembler/core/ContextStore.hpp"
#include "context_assembler/core/Types.hpp"
#include <iostream>
#include <unordered_map>

using namespace hcm;

int main()
{
    ContextStore store;

    RelevanceMap relevanceMap;

    TopicID vulkanTopic = store.createTopic();
    TopicID printTopic  = store.createTopic();

    MessageID m1 = store.addMessage({
        .turnIndex = 1,
        .role = Role::User,
        .content = "Target hardware: GPU mobile Tile-Based (Adreno 740), no raytracing.",
        .tokenCount = 25,
        .persistentImportance = 0.90f
    });
    relevanceMap.values[m1] = 0.15f;
    store.assignMessageToTopic(m1, vulkanTopic, 1.0f);

    // Turno 2: Scelta vecchia poi superata
    MessageID m2 = store.addMessage({
        .turnIndex = 2,
        .role = Role::Assistant,
        .content = "Usiamo Forward Rendering tradizionale con MSAA 4x.",
        .tokenCount = 20,
        .status = InfoStatus::Superseded, // Verrà scartato dall'assembler
        .persistentImportance = 0.30f
    });
    relevanceMap.values[m2] = 0.40f;
    store.assignMessageToTopic(m2, vulkanTopic, 1.0f);

    // Turno 3: Digressione su altro topic (Stampa 3D)
    MessageID m3 = store.addMessage({
        .turnIndex = 3,
        .role = Role::User,
        .content = "Che temperatura consigli per il PETG sul piatto in PEI?",
        .tokenCount = 20,
        .persistentImportance = 0.20f
    });
    relevanceMap.values[m3] = 0.05f;
    store.assignMessageToTopic(m3, printTopic, 1.0f);

    // Turno 4: Nuova decisione che dipende dal vincolo del turno 1 (m1)
    MessageID m4 = store.addMessage({
        .turnIndex = 4,
        .role = Role::Assistant,
        .content = "Meglio usare Subpass Vulkan per sfruttare la tile memory della GPU.",
        .tokenCount = 30,
        .persistentImportance = 0.70f
    });
    relevanceMap.values[m4] = 0.95f;
    store.assignMessageToTopic(m4, vulkanTopic, 1.0f);
    // m4 dipende da m1: anche se m1 ha queryRelevance bassa, l'assembler deve trascinarlo dentro!
    store.addRelation(m4, MessageRelation{m1, RelationType::DependsOn, 1.0f});

    // 3. Esecuzione Context Assembler con budget stretto (60 token)
    AssemblerConfig config;
    config.tokenBudget = 60;
    ContextAssembler assembler(config);

    AssembledContext ctx = assembler.assemble(store, {TopicAssignment{vulkanTopic, 1.0f}}, relevanceMap);

    // 4. Stampa risultati
    std::cout << "Candidati valutati: " << ctx.candidateCount << "\n";
    std::cout << "Dipendenze risolte: " << ctx.dependenciesResolved << "\n";
    std::cout << "Token usati:        " << ctx.totalTokensUsed << " / " << config.tokenBudget << "\n\n";

    std::cout << "--- Contesto assemblato (in ordine cronologico) ---\n";
    for (const MessageNode* msg : ctx.selectedMessages) {
        std::cout << "[Turn " << msg->turnIndex << "] (" << msg->tokenCount << " tok): "
                  << msg->content << "\n";
    }

    return 0;

}