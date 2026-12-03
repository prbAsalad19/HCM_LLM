#include "ContextStore.hpp"

#include <algorithm>

namespace hcm
{

MessageID ContextStore::addMessage(MessageNode node)
{
    MessageID id{m_nextMessageId++};
    node.id = id;
    m_messages.emplace(id, std::move(node));
    return id;
}

TopicID ContextStore::createTopic(const std::string &name, const std::vector<Embedding> &initialProtorypes)
{
    TopicID id{m_nextTopicId++};
    Topic topic;
    topic.id = id;
    topic.name = name;
    topic.prototypeEmbeddings = initialProtorypes;
    topic.isActive = true;
    m_topics.emplace(id, std::move(topic));
    return id;
}

BranchID ContextStore::createBranch(TopicID topicId, const std::string& name) 
{
    auto topicIt = m_topics.find(topicId);
    if (topicIt == m_topics.end()) 
    {
        return BranchID{0}; // ID 0 = non valido
    }

    BranchID id{m_nextBranchId++};
    Branch branch;
    branch.id = id;
    branch.topicId = topicId;
    branch.name = name;
    branch.isActive = true;

    topicIt->second.branchIds.push_back(id);
    m_branches.emplace(id, std::move(branch));
    return id;
}

void ContextStore::assignMessageToTopic(MessageID msgId, TopicID topicId, float confidence) 
{
    auto msgIt = m_messages.find(msgId);
    auto topicIt = m_topics.find(topicId);
    if (msgIt == m_messages.end() || topicIt == m_topics.end()) return;

    msgIt->second.topics.push_back(TopicAssignment{topicId, confidence});
    topicIt->second.lastActivityTurn = std::max(topicIt->second.lastActivityTurn, 
                                                static_cast<uint64_t>(msgIt->second.turnIndex));
}

void ContextStore::assignMessageToBranch(MessageID msgId, BranchID branchId, float confidence) 
{
    auto msgIt = m_messages.find(msgId);
    auto branchIt = m_branches.find(branchId);
    if (msgIt == m_messages.end() || branchIt == m_branches.end()) return;

    msgIt->second.branches.push_back(BranchAssignment{branchId, confidence});
    branchIt->second.messageIds.push_back(msgId);
}

void ContextStore::addRelation(MessageID sourceMsgId, MessageRelation relation) 
{
    auto msgIt = m_messages.find(sourceMsgId);
    if (msgIt == m_messages.end()) return;
    msgIt->second.relations.push_back(relation);
}

void ContextStore::updateMessageStatus(MessageID msgId, InfoStatus newStatus) 
{
    if (auto it = m_messages.find(msgId); it != m_messages.end()) 
    {
        it->second.status = newStatus;
    }
}

void ContextStore::updateImportanceScores(MessageID msgId, float persistent, float relevance) 
{
    if (auto it = m_messages.find(msgId); it != m_messages.end()) 
    {
        it->second.persistentImportance = persistent;
        it->second.queryRelevance = relevance;
    }
}

const MessageNode* ContextStore::getMessage(MessageID id) const 
{
    auto it = m_messages.find(id);
    return (it != m_messages.end()) ? &it->second : nullptr;
}

MessageNode* ContextStore::getMutableMessage(MessageID id) 
{
    auto it = m_messages.find(id);
    return (it != m_messages.end()) ? &it->second : nullptr;
}

const Topic* ContextStore::getTopic(TopicID id) const 
{
    auto it = m_topics.find(id);
    return (it != m_topics.end()) ? &it->second : nullptr;
}

Topic* ContextStore::getMutableTopic(TopicID id) 
{
    auto it = m_topics.find(id);
    return (it != m_topics.end()) ? &it->second : nullptr;
}

const Branch* ContextStore::getBranch(BranchID id) const 
{
    auto it = m_branches.find(id);
    return (it != m_branches.end()) ? &it->second : nullptr;
}

std::vector<const MessageNode*> ContextStore::getMessagesByTopic(TopicID topicId, float minConfidence) const 
{
    std::vector<const MessageNode*> result;
    for (const auto& [id, node] : m_messages) 
    {
        for (const auto& assignment : node.topics) 
        {
            if (assignment.topicId == topicId && assignment.confidence >= minConfidence) 
            {
                result.push_back(&node);
                break;
            }
        }
    }
    return result;
}

std::vector<const MessageNode*> ContextStore::getMessagesByBranch(BranchID branchId) const 
{
    std::vector<const MessageNode*> result;
    const Branch* branch = getBranch(branchId);
    if (!branch) return result;

    result.reserve(branch->messageIds.size());
    for (MessageID msgId : branch->messageIds) 
    {
        if (const MessageNode* msg = getMessage(msgId)) 
        {
            result.push_back(msg);
        }
    }
    return result;
}

std::vector<const Topic*> ContextStore::getActiveTopics() const 
{
    std::vector<const Topic*> result;
    for (const auto& [id, topic] : m_topics) 
    {
        if (topic.isActive) 
        {
            result.push_back(&topic);
        }
    }
    return result;
}

}