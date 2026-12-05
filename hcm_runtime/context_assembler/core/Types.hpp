#pragma once

#include <string>
#include <unordered_map>
#include <vector>
#include <cstdint>
#include <compare>
//#include <optional>

namespace hcm
{

struct MessageID 
{
    uint64_t value;

    bool operator==(const MessageID& other) const noexcept = default;
    bool operator!=(const MessageID& other) const noexcept = default;
    bool operator<(const MessageID& other) const noexcept { return value < other.value; }
    bool operator>(const MessageID& other) const noexcept { return value > other.value; }
    bool operator<=(const MessageID& other) const noexcept { return value <= other.value; }
    bool operator>=(const MessageID& other) const noexcept { return value >= other.value; }
};

struct TopicID 
{
    uint32_t value;

    bool operator==(const TopicID& other) const noexcept = default;
    bool operator!=(const TopicID& other) const noexcept = default;
    bool operator<(const TopicID& other) const noexcept { return value < other.value; }
    bool operator>(const TopicID& other) const noexcept { return value > other.value; }
    bool operator<=(const TopicID& other) const noexcept { return value <= other.value; }
    bool operator>=(const TopicID& other) const noexcept { return value >= other.value; }
};

struct BranchID 
{
    uint32_t value;

    bool operator==(const BranchID& other) const noexcept = default;
    bool operator!=(const BranchID& other) const noexcept = default;
    bool operator<(const BranchID& other) const noexcept { return value < other.value; }
    bool operator>(const BranchID& other) const noexcept { return value > other.value; }
    bool operator<=(const BranchID& other) const noexcept { return value <= other.value; }
    bool operator>=(const BranchID& other) const noexcept { return value >= other.value; }
};

struct TopicAssignment 
{
    TopicID topicId;
    float confidence = 1.0f;
};

struct BranchAssignment 
{
    BranchID branchId;
    float confidence = 1.0f;
};

enum class Role
{
    System,
    User,
    Assistant
};

enum class RelationType 
{
    Continues,
    Answers,
    References,
    Corrects,
    Updates,
    Contradicts,
    Elaborates,
    DependsOn,
    NewBranch
};

enum class InfoStatus 
{
    Active,
    Historical,
    Superseded,
    Redundant,
    Archived
};

struct MessageRelation
{
    MessageID targetMessageId;
    RelationType type;
    float confidence = 1.0f;
};

struct Embedding 
{
    std::vector<float> values;
    uint32_t dimension = 0;
};

struct MessageNode
{
    MessageID id;
    uint32_t turnIndex;
    Role role = Role::User;
    std::string content;
    uint32_t tokenCount = 0;

    // state and hierarchy
    std::vector<TopicAssignment> topics;
    std::vector<BranchAssignment> branches;
    InfoStatus status = InfoStatus::Active;
    std::vector<MessageRelation> relations;

    float persistentImportance = 0.0f; // long term value

    Embedding semanticEmbedding;
};

struct Branch 
{
    BranchID id;
    TopicID topicId;
    std::vector<MessageID> messageIds;
    bool isActive = true;
};

struct Topic 
{
    TopicID id;
    std::vector<BranchID> branchIds;
    std::vector<Embedding> prototypeEmbeddings;
    uint64_t lastActivityTurn = 0;
    bool isActive = true;
};

}

namespace std 
{
    
template <> struct hash<hcm::MessageID> 
{
    size_t operator()(const hcm::MessageID& id) const noexcept 
    {
        return hash<uint64_t>{}(id.value);
    }
};
template <> struct hash<hcm::TopicID> 
{
    size_t operator()(const hcm::TopicID& id) const noexcept 
    {
        return hash<uint32_t>{}(id.value);
    }
};
template <> struct hash<hcm::BranchID> 
{
    size_t operator()(const hcm::BranchID& id) const noexcept 
    {
        return hash<uint32_t>{}(id.value);
    }
};

}

namespace hcm 
{

struct RelevanceMap
{
    std::unordered_map<MessageID, float> values;

    RelevanceMap() = default;
    RelevanceMap(std::unordered_map<MessageID, float> v) : values(std::move(v)) {}

    RelevanceMap& operator=(std::unordered_map<MessageID, float> v) {
        values = std::move(v);
        return *this;
    }

    bool operator==(const RelevanceMap& other) const noexcept = default;
};

}