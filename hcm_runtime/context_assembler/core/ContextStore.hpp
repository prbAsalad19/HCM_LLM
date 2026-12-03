#pragma  once

#include "Types.hpp"
#include <unordered_map>
#include <vector>
#include <optional>

namespace hcm
{
    
class ContextStore
{
public:
    ContextStore() = default;
    
    MessageID addMessage(MessageNode node);
    TopicID createTopic(const std::string& name, const std::vector<Embedding>& initialProtorypes = {});
    BranchID createBranch(TopicID topicId, const std::string& name);

    void assignMessageToTopic(MessageID msgId, TopicID topicId, float confidence = 1.0f);
    void assignMessageToBranch(MessageID msgId, BranchID branchId, float confidence = 1.0f);
    void addRelation(MessageID sourceMsgId, MessageRelation relation);

    void updateMessageStatus(MessageID msgId, InfoStatus newStatus);
    void updateImportanceScores(MessageID msgId, float persistent, float relevance);

    const MessageNode* getMessage(MessageID id) const;
    MessageNode* getMutableMessage(MessageID id);
    const Topic* getTopic(TopicID id) const;
    Topic* getMutableTopic(TopicID id);
    const Branch* getBranch(BranchID id) const;

    std::vector<const MessageNode*> getMessagesByTopic(TopicID topicId, float minConfidence = 0.0f) const;
    std::vector<const MessageNode*> getMessagesByBranch(BranchID branchId) const;
    std::vector<const Topic*> getActiveTopics() const;
    const std::unordered_map<MessageID, MessageNode>& getAllMessages() const { return m_messages; }

private:
    uint64_t m_nextMessageId = 1;
    uint32_t m_nextTopicId = 1;
    uint32_t m_nextBranchId = 1;

    std::unordered_map<MessageID, MessageNode> m_messages;
    std::unordered_map<TopicID, Topic> m_topics;
    std::unordered_map<BranchID, Branch> m_branches;
};

}
