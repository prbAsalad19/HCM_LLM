# Hierarchical Context Management for Large Language Models

> A modular, hierarchical context-management architecture designed to organize, analyze, prioritize, and compress conversational history before it is passed to a pretrained Large Language Model.

**Project status:** Research / Experimental  
**Primary goal:** Improve long-context management without modifying the internal architecture or weights of the target LLM.

---

## 1. Overview

Large Language Models (LLMs) operate on a finite context window. As conversations grow, the amount of information that must be processed increases, leading to several problems:

- Increasing input token consumption.
- Higher inference latency and computational costs.
- Accumulation of irrelevant or redundant information.
- Difficulty retrieving information from earlier parts of a conversation.
- Loss of important details when using simple truncation or sliding-window approaches.
- Difficulty maintaining relationships between messages across long conversations.

This project explores an external, hierarchical context-management system that processes conversational history before passing it to a pretrained LLM.

Instead of modifying the target model's Self-Attention mechanism, the system acts as an intelligent preprocessing layer.

Its purpose is to determine:

1. Which topics exist in the conversation.
2. Which messages belong to each topic.
3. How messages relate to one another.
4. Which information should be retained.
5. Which information is relevant to the current request.
6. How to reconstruct a compact but coherent context for the target LLM.

The target LLM remains independent of the context-management architecture. Models such as Qwen can be used without changing their internal Transformer structure.

## 2. Core Architecture

The proposed system consists of five main components:

1. Topic Manager
2. Branch Manager
3. Importance Predictor
4. Context Assembler
5. Pretrained LLM

Each component operates at a different level of abstraction.

```mermaid
flowchart TD
    A["Conversation History"] --> B["Semantic Encoder"]
    B --> C["Topic Manager"]
    C --> D["Branch Manager"]
    D --> E["Importance Predictor"]
    E --> F["Context Assembler"]
    F --> G["Pretrained LLM"]

    C -.-> H["Topic Memory"]
    D -.-> I["Branch / Relation Memory"]
    E -.-> J["Importance Memory"]
    
    H -.-> C
    I -.-> D
    J -.-> E
```

The architecture is hierarchical: each stage reduces uncertainty and narrows down the information that needs to be considered by subsequent stages.

### 2.1 Topic Manager

**Purpose:** Organize the conversation into independent but potentially related topics.

The Topic Manager operates at the macro level of conversational organization.

It identifies the subject of incoming messages and determines whether they belong to an existing topic or require a new one.

For example, a conversation may contain:

- Graphics engine development
- 3D printing
- Local AI development
- Computer hardware
- Programming languages

Each topic maintains its own collection of conversational branches.

#### Semantic representation

The system uses vector representations (embeddings) to represent messages, conversational turns, and topics.

A conversational turn can consist of:

- User prompt
- Assistant response

However, the system should also support individual messages and semantic segments, since a single turn may contain multiple subjects.

The Topic Manager compares new embeddings against existing topic representations.

A similarity function such as cosine similarity can be used:

\[
\operatorname{sim}(a,b)=
\frac{a\cdot b}{\|a\|\|b\|}
\]

This allows the system to retrieve candidate topics based on semantic similarity.

A simple similarity threshold can serve as an initial baseline, but the final classification should also consider:

- Existing topic representations.
- Previous representative messages.
- Active conversational context.
- Topic history.
- Explicit topic changes.
- Contextual relationships with previous turns.

A single vector should not necessarily represent an entire topic. A topic may evolve or contain multiple subtopics. Maintaining multiple representative embeddings or prototypes is therefore preferable to relying exclusively on a single averaged vector.

#### Context inheritance

A major challenge is that many conversational messages are ambiguous without their preceding context.

Example:

```text
User: How should I implement deferred rendering in Vulkan?
Assistant: You should consider using a G-buffer.
User: Why?
```

The last message contains almost no semantic information about its topic.

A message-only embedding may fail to identify its subject.

The Topic Manager should therefore also consider conversational state, including:

- Currently active topic.
- Currently active branch.
- Previous message identifiers.
- Candidate topics retrieved through semantic similarity.

This enables contextual inheritance: a message can inherit its topic from an ongoing conversation when its meaning depends on previous messages.

Context inheritance must not be unconditional. Explicit topic changes and unrelated requests must still be detected.

#### Topic representation

A topic should maintain metadata such as:

- Unique topic identifier.
- Topic name or description.
- Representative embeddings.
- Associated branches.
- Relevant messages.
- Last activity.
- Active or archived status.

The Topic Manager should process incoming information incrementally rather than repeatedly analyzing the entire conversation.

### 2.2 Branch Manager

**Purpose:** Understand relationships between messages inside a topic.

The Branch Manager operates at a more detailed level than the Topic Manager.

A topic may contain multiple independent discussions, questions, decisions, corrections, and dependencies.

For example:

```text
Topic: Graphics Engine

Branch A: Renderer Architecture
Branch B: Vulkan Synchronization
Branch C: Resource Management
Branch D: Texture Streaming
```

The Branch Manager identifies which messages belong together and how they relate.

#### Relationship classification

Potential relationship types include:

| Relationship | Description |
|---|---|
| CONTINUES | Continues an existing discussion. |
| ANSWERS | Answers a previous question. |
| REFERENCES | Refers to an earlier message or concept. |
| CORRECTS | Corrects previously provided information. |
| UPDATES | Updates an earlier decision or constraint. |
| CONTRADICTS | Conflicts with previous information. |
| ELABORATES | Adds details to an existing explanation. |
| DEPENDS_ON | Requires information from another message. |
| NEW_BRANCH | Starts a distinct discussion. |

These relationships form a graph of conversational dependencies.

For example:

```mermaid
flowchart TD
    A["Question: Which graphics API?"]
    B["Comparison: Vulkan vs DirectX"]
    C["Decision: Use Vulkan"]
    D["Question: How to manage textures?"]
    E["Explanation: Texture streaming"]

    A --> B
    B --> C
    C --> D
    D --> E
```

The graph allows the system to understand that a decision may be more relevant than the discussion that preceded it, while still preserving the original information.

#### Context compression

The Branch Manager identifies information that can be represented more efficiently.

Examples:

- Repeated questions and answers.
- Superseded decisions.
- Redundant explanations.
- Corrections to outdated information.
- Messages that depend on other messages.

The objective is not to delete the conversation blindly, but to construct a structured representation of its relevant information.

Original messages should remain recoverable.

The Branch Manager should distinguish between:

- Active information.
- Historical information.
- Superseded information.
- Redundant information.
- Archived information.

A previous decision should not be permanently discarded merely because a newer decision exists. Its historical relevance may still matter.

### 2.3 Importance Predictor

**Purpose:** Determine which information deserves to be retained and which information is useful for the current request.

The Importance Predictor operates on information selected and organized by the previous components.

It uses two complementary importance dimensions.

#### A. Persistent importance

Measures the long-term value of information independently of the current request.

Examples:

- Important project decisions.
- Hardware specifications.
- User-defined constraints.
- Technical configurations.
- Long-term objectives.

Such information should remain accessible even when it is not immediately relevant.

#### B. Query-conditioned relevance

Measures how useful a piece of information is for answering the current request.

For example, if the user asks about Vulkan synchronization, information about Vulkan command buffers and synchronization should receive high relevance.

Information about an unrelated 3D-printing project should receive low relevance.

#### Combined scoring

The predictor maintains separate scores:

```text
persistent_importance
query_relevance
```

A later selection stage can combine them according to the available context budget and retrieval requirements.

Keeping these scores separate prevents an important piece of information from being permanently forgotten simply because it is irrelevant to the current query.

### 2.4 Context Assembler

**Purpose:** Construct the final context passed to the target LLM.

The Context Assembler receives:

- Selected messages.
- Relevant information extracted from branches.
- Important decisions and constraints.
- Required dependencies.
- Relevant historical information.

It reconstructs a coherent context while respecting a configurable token budget.

The output should not consist of arbitrary isolated tokens.

Instead, the system should initially operate on semantic units such as:

- Complete messages.
- Message segments.
- Facts.
- Decisions.
- Explanations.
- Related message groups.

This preserves linguistic coherence and makes the resulting context easier for the target LLM to interpret.

Each selected item should ideally retain its source identifier, allowing information to be traced back to the original conversation.

### 2.5 Pretrained LLM

**Purpose:** Generate the final response using the reconstructed context.

The target LLM receives the current user request and the context assembled by the previous components.

Its internal architecture remains unchanged.

The project does not attempt to replace Self-Attention, modify the target model's KV cache, or implement a new Transformer architecture.

Instead, it reduces the amount of conversational information that must be supplied to the model.

Potential target models include Qwen and other pretrained autoregressive LLMs.

---

## 3. Processing Pipeline

The intended processing sequence is:

### Stage 1 — Input

Receive a new conversational turn, including the user prompt and assistant response when available.

### Stage 2 — Semantic Encoding

Generate vector representations for the new message, turn, or semantic segments.

These embeddings are used internally for classification and retrieval. They do not need to be converted into tokens for the target LLM.

### Stage 3 — Topic Assignment

The Topic Manager retrieves candidate topics and determines whether the new information:

- Continues the current topic.
- Returns to a previous topic.
- Starts a new topic.
- Relates to multiple existing topics.

The selected topic is updated incrementally.

### Stage 4 — Branch Analysis

The Branch Manager identifies relationships between the new information and existing messages in the selected topic.

It updates the branch structure and identifies redundant, outdated, or dependent information.

### Stage 5 — Importance Estimation

The Importance Predictor calculates persistent importance and relevance to the current request.

### Stage 6 — Context Selection

The system selects the information necessary to answer the current request while respecting the available context budget.

### Stage 7 — Context Assembly

The Context Assembler reconstructs the selected information into a coherent sequence.

### Stage 8 — LLM Inference

The assembled context is passed to the pretrained LLM together with the current request.

---

## 4. Problems This Architecture Attempts to Solve

### 4.1 Context Window Limitations

Traditional LLMs have a finite context window.

This architecture attempts to reduce unnecessary context consumption by selecting information according to its topic, relationships, and importance.

### 4.2 Irrelevant Historical Information

Long conversations frequently contain discussions unrelated to the current request.

Topic organization allows the system to retrieve relevant portions of the conversation without supplying everything to the LLM.

### 4.3 Loss of Long-Term Information

Simple sliding-window approaches remove old messages regardless of their importance.

This architecture attempts to preserve important historical information independently of its position in the conversation.

### 4.4 Conversational Dependencies

Messages frequently depend on information that appeared many turns earlier.

The Branch Manager maintains explicit relationships between messages to preserve these dependencies.

### 4.5 Topic Drift

Conversations can gradually move from one subject to another.

A topic represented by a single embedding may become inaccurate as its contents evolve.

Maintaining multiple semantic prototypes and historical examples should make topic retrieval more robust.

### 4.6 Context-Dependent Messages

Short messages such as "Why?", "What about the second option?" or "Can you explain that?" cannot reliably be classified independently.

Context inheritance allows the Topic Manager to use the active conversational state when interpreting ambiguous messages.

---

## 5. Design Principles

The following principles guide the implementation.

1. **External architecture:** The target LLM should not require internal architectural modifications.
2. **Modularity:** Each component should be independently testable and replaceable.
3. **Incremental processing:** New messages should update existing state instead of triggering a complete reprocessing of the conversation.
4. **Recoverability:** Original messages should remain available even after compression.
5. **Hierarchical organization:** Topics, branches, relationships, and importance should be handled at separate levels.
6. **Semantic coherence:** Context compression should preserve meaningful information units instead of arbitrarily removing individual tokens.
7. **Model independence:** The context-management layer should be compatible with different pretrained LLMs.
8. **Measurable improvements:** Each component should demonstrate improvements through controlled experiments.

---

## 6. Training Strategy

The project involves training separate models for different responsibilities.

The initial plan is to develop:

- A Topic Manager model.
- A Branch Manager model.
- An Importance Predictor model.

These models should be trained and evaluated independently before being integrated.

### Topic Manager training

The dataset should contain conversational turns labeled according to their relationship with existing topics.

Possible labels:

```text
NEW_TOPIC
CONTINUE_TOPIC
RETURN_TO_TOPIC
RELATED_TOPIC
MULTIPLE_TOPICS
```

Training examples should include:

- Clear topic continuations.
- Gradual topic transitions.
- Explicit topic changes.
- Returns to old discussions.
- Ambiguous messages.
- Messages containing multiple subjects.
- Short context-dependent messages.

### Branch Manager training

The dataset should contain message pairs or groups with explicit relationship labels.

Possible labels:

```text
CONTINUES
ANSWERS
REFERENCES
CORRECTS
UPDATES
CONTRADICTS
ELABORATES
DEPENDS_ON
NEW_BRANCH
```

The model should learn relationships beyond simple semantic similarity.

### Importance Predictor training

The dataset should contain information units with:

- Persistent importance labels or scores.
- Query-conditioned relevance labels or scores.

Training examples should include both important information that is currently irrelevant and information that is temporarily relevant but not important in the long term.

### Model design

Small neural models are initially preferred because these components are intended to operate as preprocessing systems rather than general-purpose language models.

The project should compare different approaches, including:

- Embedding similarity baselines.
- Small neural classifiers.
- Fine-tuned pretrained encoders.
- Hybrid retrieval and classification systems.

Model size alone is not an indicator of quality. Dataset quality, label consistency, and evaluation methodology are equally important.

---

## 7. Evaluation Strategy

The architecture must be evaluated against simpler alternatives.

Suggested baselines:

1. Full conversation context.
2. Fixed-size sliding window.
3. Embedding-based retrieval.
4. Topic-only retrieval.
5. Complete hierarchical context management.

The same target LLM and generation settings should be used whenever possible.

### Important metrics

| Metric | Purpose |
|---|---|
| Topic classification accuracy | Measures topic assignment quality. |
| Branch relation F1 | Measures relationship classification. |
| Retrieval precision | Measures how much retrieved information is relevant. |
| Retrieval recall | Measures whether necessary information is retained. |
| Context compression ratio | Measures reduction in context size. |
| Token count | Measures actual LLM input consumption. |
| End-to-end latency | Measures total preprocessing and inference time. |
| Answer quality | Measures whether compression damages the final response. |
| False deletion rate | Measures how often necessary information is excluded. |

A particularly important experiment is to compare answer quality at a fixed context-token budget.

Reducing the context is not sufficient if the resulting answers become worse.

The objective is to maximize useful information retained per input token.

---

## 8. Expected Challenges and Limitations

Several challenges remain open research questions.

### Semantic ambiguity

Different topics may share similar vocabulary and concepts.

Similarity alone cannot reliably determine conversational topic membership.

### Topic evolution

A topic may change over time, requiring multiple prototypes or dynamically updated representations.

### Mixed-topic messages

A single message may contain several independent subjects. Semantic segmentation and multi-topic assignment may be necessary.

### Implicit references

Short messages often depend on earlier conversational information and require contextual interpretation.

### Relationship complexity

Some relationships are not strictly linear. A message may answer multiple questions or depend on several previous decisions.

### Information loss

Incorrect compression may remove information needed later.

For this reason, original conversation data should remain recoverable.

### Computational overhead

The preprocessing layer introduces additional computation.

Its cost must be lower than the benefits obtained through reduced LLM context consumption, or otherwise provide a meaningful improvement in answer quality.

---

## 9. Development Roadmap

The project should be developed incrementally.

### Phase 1 — Data Representation

- Define conversation, topic, branch, and message data structures.
- Implement message identifiers and source references.
- Define the relationship schema.
- Establish a persistent context store.

### Phase 2 — Topic Manager

- Implement embedding generation.
- Implement topic candidate retrieval.
- Implement similarity-based topic assignment.
- Add contextual inheritance.
- Develop and evaluate the Topic Manager classifier.

### Phase 3 — Branch Manager

- Implement message relationship classification.
- Build the branch dependency graph.
- Implement redundancy and superseded-information detection.
- Develop and evaluate the Branch Manager model.

### Phase 4 — Importance Predictor

- Define persistent importance.
- Define query-conditioned relevance.
- Develop the predictor.
- Evaluate information retention and retrieval quality.

### Phase 5 — Context Assembler

- Implement context selection.
- Implement token-budget management.
- Preserve dependencies between selected messages.
- Reconstruct coherent context sequences.

### Phase 6 — LLM Integration

- Integrate the complete preprocessing pipeline with a pretrained LLM.
- Test different target models.
- Measure context reduction and inference performance.

### Phase 7 — Optimization

- Improve incremental processing.
- Optimize retrieval.
- Reduce preprocessing latency.
- Evaluate alternative model architectures and training strategies.

---

## 10. Final Objective

The long-term objective is to create an independent context-management system capable of maintaining structured, persistent, and efficiently retrievable conversational knowledge.

The system should allow a pretrained LLM to operate on a compact representation of a potentially very large conversation without losing the information and relationships necessary to answer the current request.

The central idea is:

**Do not make the LLM process the entire conversation. Make an external system understand, organize, and select the conversation before the LLM receives it.**

The project is experimental. The proposed architecture and training strategy are hypotheses to be validated through implementation and controlled evaluation.