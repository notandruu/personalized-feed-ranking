"""PyTorch embedding model for user-content ranking."""

import torch
import torch.nn as nn


class EmbeddingRanker(nn.Module):
    """
    Learns user and content embeddings from implicit feedback.
    Scores a user-content pair as the dot product of their embeddings.
    """

    def __init__(self, num_users: int, num_content: int, embedding_dim: int = 64):
        super().__init__()
        self.user_embeddings = nn.Embedding(num_users + 1, embedding_dim, padding_idx=0)
        self.content_embeddings = nn.Embedding(num_content + 1, embedding_dim, padding_idx=0)

        # Xavier init for stable training
        nn.init.xavier_uniform_(self.user_embeddings.weight)
        nn.init.xavier_uniform_(self.content_embeddings.weight)

    def forward(self, user_ids: torch.Tensor, content_ids: torch.Tensor) -> torch.Tensor:
        u = self.user_embeddings(user_ids)
        c = self.content_embeddings(content_ids)
        return (u * c).sum(dim=-1)

    def score_single(self, user_id: int, content_id: int) -> float:
        """Score one user-content pair. Used during inference."""
        with torch.no_grad():
            u = torch.tensor([user_id], dtype=torch.long)
            c = torch.tensor([content_id], dtype=torch.long)
            return self.forward(u, c).item()

    def score_batch(self, user_id: int, content_ids: list[int]) -> list[float]:
        """Score one user against many content items efficiently."""
        with torch.no_grad():
            u = torch.tensor([user_id] * len(content_ids), dtype=torch.long)
            c = torch.tensor(content_ids, dtype=torch.long)
            scores = self.forward(u, c)
            return scores.tolist()
