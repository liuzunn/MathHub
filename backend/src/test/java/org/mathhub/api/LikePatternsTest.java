package org.mathhub.api;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class LikePatternsTest {

    @Test
    void escapesPercentAndUnderscore() {
        assertEquals("%50\\%\\_x%", LikePatterns.contains("50%_x"));
    }

    @Test
    void doublesBackslashes() {
        assertEquals("%a\\\\b%", LikePatterns.contains("a\\b"));
    }

    @Test
    void stripsPlainTextAndKeepsDelimiters() {
        assertEquals("%线性规划%", LikePatterns.contains("  线性规划  "));
    }
}
