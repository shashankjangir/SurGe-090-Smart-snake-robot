"""The learned policy's network. The robot part sees only what the real robot measures.

During training a second network judges each action. It exists only in the simulator, so it may also see what the robot
cannot measure: the load on every part of the belly, how each segment lies, the floor friction and the robot's weight.
"""
import torch
from stable_baselines3.common.policies import ActorCriticPolicy

from training.goal_policy import OBSERVATIONS


class RobotView(torch.nn.Module):
    """Drops the numbers that only the judge may see. They come after the robot's own."""

    def forward(self, seen):
        return seen[..., :OBSERVATIONS]


class SimpleRobotPolicy(ActorCriticPolicy):
    def _build_mlp_extractor(self):
        super()._build_mlp_extractor()
        first, *rest = self.mlp_extractor.policy_net
        self.mlp_extractor.policy_net = torch.nn.Sequential(
            RobotView(), torch.nn.Linear(OBSERVATIONS, first.out_features), *rest).to(self.device)
