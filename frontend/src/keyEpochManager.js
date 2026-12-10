/**
 * Key-epoch versioning and rotation manager for encrypted offline drafts.
 */
export class KeyEpochManager {
  constructor(initialEpoch = 1, keyGenerator = null) {
    this.activeEpoch = initialEpoch;
    this.keys = new Map();
    this.records = new Map();
    this.keyGenerator =
      keyGenerator ||
      ((epoch) => `epoch-key-${epoch}-${Math.random().toString(36).slice(2, 10)}`);
    this.keys.set(this.activeEpoch, this.keyGenerator(this.activeEpoch));
  }

  saveRecord(id, plaintextObj) {
    const key = this.keys.get(this.activeEpoch);
    const payload = JSON.stringify({ data: plaintextObj, keyTag: key });
    this.records.set(id, { keyEpoch: this.activeEpoch, ciphertext: payload });
  }

  readRecord(id) {
    const env = this.records.get(id);
    if (!env) return null;
    if (!this.keys.has(env.keyEpoch)) {
      throw new Error(`Missing key for epoch ${env.keyEpoch}`);
    }
    return JSON.parse(env.ciphertext).data;
  }

  rotateEpoch() {
    const prevEpoch = this.activeEpoch;
    const nextEpoch = prevEpoch + 1;
    this.keys.set(nextEpoch, this.keyGenerator(nextEpoch));
    this.activeEpoch = nextEpoch;

    for (const [id, env] of this.records.entries()) {
      if (env.keyEpoch !== nextEpoch) {
        const plain = this.readRecord(id);
        this.saveRecord(id, plain);
      }
    }

    this.keys.delete(prevEpoch);
    return { activeEpoch: this.activeEpoch, retiredEpoch: prevEpoch };
  }
}
