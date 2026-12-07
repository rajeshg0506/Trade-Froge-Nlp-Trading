class ConditionEvaluator:

    @staticmethod
    def ema_cross_above(df, fast, slow, index):

        if index == 0:
            return False

        prev_fast = df[f"EMA_{fast}"].iloc[index - 1]
        prev_slow = df[f"EMA_{slow}"].iloc[index - 1]

        curr_fast = df[f"EMA_{fast}"].iloc[index]
        curr_slow = df[f"EMA_{slow}"].iloc[index]

        return (
            prev_fast <= prev_slow
            and
            curr_fast > curr_slow
        )

    @staticmethod
    def ema_cross_below(df, fast, slow, index):

        if index == 0:
            return False

        prev_fast = df[f"EMA_{fast}"].iloc[index - 1]
        prev_slow = df[f"EMA_{slow}"].iloc[index - 1]

        curr_fast = df[f"EMA_{fast}"].iloc[index]
        curr_slow = df[f"EMA_{slow}"].iloc[index]

        return (
            prev_fast >= prev_slow
            and
            curr_fast < curr_slow
        )

    @staticmethod
    def rsi_above(df, level, index):
        return df["RSI_14"].iloc[index] > level

    @staticmethod
    def rsi_below(df, level, index):
        return df["RSI_14"].iloc[index] < level