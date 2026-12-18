from typing import Callable

EFFECT_REGISTRY: dict[str, Callable] = {}


def register_effect(effect_id: str):
  """デコレータを付けるだけで固有効果が自動登録される"""
  def decorator(func: Callable):
    EFFECT_REGISTRY[effect_id] = func
    return func
  return decorator


def trigger_effect(effect_id: str, player, context=None):
  """登録済みの効果を実行（未登録や 'none' なら何もしない）"""
  func = EFFECT_REGISTRY.get(effect_id)
  if func:
    func(player, context)


# --- 固有効果カタログ（増やすときは下に数行書くだけ！） ---

@register_effect("gauntlet_buff")
def on_gauntlet_dodge(player, context=None):
  """籠手で回避したら次の攻撃ダメージを1.5倍にする"""
  player.next_attack_multiplier = 1.5
