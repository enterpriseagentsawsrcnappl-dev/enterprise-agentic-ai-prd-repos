# Main control flow of the local hash embedder (library, not an agent)
This module is a library with no agent loop, so the diagram shows the control flow of LocalHashEmbedder when it turns text into a vector. The steps follow _features, _vector and the normalisation at the end of the method. The Azure path is a single delegating call and is shown in the request flow.

```mermaid
stateDiagram-v2
  state "Tokenise and drop stop words" as Tokenise
  state "Add bigram features" as Bigrams
  state "Hash feature to index and sign" as Hash
  state "Accumulate weighted counts" as Accumulate
  state "L2 normalise" as Normalise
  [*] --> Tokenise : embed_query or embed_documents
  Tokenise --> Bigrams : tokens found
  Tokenise --> Normalise : no tokens
  Bigrams --> Hash : unigram and bigram counter
  Hash --> Accumulate : index from blake2b digest
  Accumulate --> Normalise : next feature
  Normalise --> [*] : vector of dimensions length
```
