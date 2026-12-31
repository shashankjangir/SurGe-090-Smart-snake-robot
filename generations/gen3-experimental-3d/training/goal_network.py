"""The brain's network. The robot part sees only what the real robot measures.

During training a second network judges each action. It exists only in the simulator, so it may also see what the robot
cannot measure: the load on every part of the belly, how each segment lies, the floor friction and the robot's weight.
"""
import torch
from stable_baselines3.common.distributions import DiagGaussianDistribution
from stable_baselines3.common.policies import ActorCriticPolicy

from training.gait_bank import GAITS
from training.goal_policy import ACTIONS, HELPFUL, OBSERVATIONS, READY

CHOICES = len(GAITS)
HEAD_START = 3.0  # an untrained brain already leans to gaits that calibration says lead to the goal; training can overrule it


class RobotView(torch.nn.Module):
    """Drops the numbers that only the judge may see. They come after the robot's own."""

    def forward(self, seen):
        self.ready, self.lean = seen[..., READY], HEAD_START * seen[..., HELPFUL]
        return seen[..., :OBSERVATIONS]


class GaitAndAdjustments(DiagGaussianDistribution):
    """One of the gaits, plus adjustments around a middle value. The gait only counts at moments when it is listened to."""

    def __init__(self):
        super().__init__(ACTIONS - 1)

    def proba_distribution_net(self, latent_dim, log_std_init=0.0):
        return torch.nn.Linear(latent_dim, CHOICES + self.action_dim), torch.nn.Parameter(torch.full((self.action_dim,), log_std_init))

    def proba_distribution(self, output, log_std):
        self.gait = torch.distributions.Categorical(logits=output[..., :CHOICES] + self.lean)
        return super().proba_distribution(output[..., CHOICES:], log_std)

    def log_prob(self, actions):
        return super().log_prob(actions[..., 1:]) + self.ready * self.gait.log_prob(actions[..., 0].long())

    def entropy(self):
        return super().entropy() + self.ready * self.gait.entropy()

    def sample(self):
        return torch.cat([self.gait.sample()[..., None].float(), super().sample()], -1)

    def mode(self):
        return torch.cat([self.gait.logits.argmax(-1, keepdim=True).float(), super().mode()], -1)


class SimpleRobotPolicy(ActorCriticPolicy):
    def __init__(self, *args, gait_prior=None, **kwargs):
        self.gait_prior = gait_prior
        super().__init__(*args, **kwargs)

    def _build(self, lr_schedule):
        self.action_dist = GaitAndAdjustments()
        super()._build(lr_schedule)
        if self.gait_prior is not None:  # gaits that passed calibration are tried more often at the start
            with torch.no_grad():
                self.action_net.bias[:CHOICES] = torch.as_tensor(self.gait_prior, dtype=torch.float32)

    def _build_mlp_extractor(self):
        super()._build_mlp_extractor()
        first, *rest = self.mlp_extractor.policy_net
        self.mlp_extractor.policy_net = torch.nn.Sequential(
            RobotView(), torch.nn.Linear(OBSERVATIONS, first.out_features), *rest).to(self.device)

    def _get_action_dist_from_latent(self, latent_pi):
        view = self.mlp_extractor.policy_net[0]
        self.action_dist.ready, self.action_dist.lean = view.ready, view.lean
        return super()._get_action_dist_from_latent(latent_pi)


class Actor(torch.nn.Module):
    """The robot part alone: observation in, best action out."""

    def __init__(self, policy):
        super().__init__()
        self.layers = torch.nn.Sequential(*policy.mlp_extractor.policy_net, policy.action_net)

    def forward(self, obs):
        output = self.layers(obs)
        choice = output[:, :CHOICES] + HEAD_START * obs[:, HELPFUL]
        return torch.cat([choice.argmax(1, keepdim=True).float(), torch.clamp(output[:, CHOICES:], -1.0, 1.0)], 1)
