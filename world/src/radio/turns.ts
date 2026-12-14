export class Turns {
  speaker = 0;
  private elapsed = 0;
  private readonly seconds: readonly number[];

  constructor(seconds: readonly number[]) {
    this.seconds = seconds;
  }

  advance(dt: number): number {
    const on = this.speaker;
    this.elapsed += dt;
    if (this.elapsed >= this.seconds[this.speaker]) {
      this.speaker = 1 - this.speaker;
      this.elapsed = 0;
    }
    return on;
  }
}
