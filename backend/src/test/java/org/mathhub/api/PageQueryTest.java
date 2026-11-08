package org.mathhub.api;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Set;

import org.junit.jupiter.api.Test;

class PageQueryTest {

    @Test
    void absentParametersKeepLegacyMode() {
        PageQuery query = PageQuery.parse(null, null);
        assertFalse(query.paged());
        assertEquals(0, query.page());
        assertEquals(0, query.size());
    }

    @Test
    void pageOnlyUsesDefaultSize() {
        PageQuery query = PageQuery.parse("2", null);
        assertTrue(query.paged());
        assertEquals(2, query.page());
        assertEquals(20, query.size());
        assertEquals(40, query.offset());
    }

    @Test
    void sizeOnlyUsesFirstPage() {
        PageQuery query = PageQuery.parse(null, "10");
        assertTrue(query.paged());
        assertEquals(0, query.page());
        assertEquals(10, query.size());
    }

    @Test
    void bothParametersAreEchoed() {
        PageQuery query = PageQuery.parse("3", "100");
        assertTrue(query.paged());
        assertEquals(3, query.page());
        assertEquals(100, query.size());
        assertEquals(300, query.offset());
    }

    @Test
    void negativePageIsRejected() {
        InvalidPageParameterException exception = assertThrows(InvalidPageParameterException.class,
                () -> PageQuery.parse("-1", null));
        assertEquals("page", exception.getField());
    }

    @Test
    void zeroAndOversizedSizeAreRejected() {
        assertEquals("size", assertThrows(InvalidPageParameterException.class,
                () -> PageQuery.parse(null, "0")).getField());
        assertEquals("size", assertThrows(InvalidPageParameterException.class,
                () -> PageQuery.parse(null, "101")).getField());
    }

    @Test
    void nonNumericAndBlankValuesAreRejected() {
        assertEquals("page", assertThrows(InvalidPageParameterException.class,
                () -> PageQuery.parse("abc", null)).getField());
        assertEquals("page", assertThrows(InvalidPageParameterException.class,
                () -> PageQuery.parse("", null)).getField());
        assertEquals("size", assertThrows(InvalidPageParameterException.class,
                () -> PageQuery.parse(null, "  ")).getField());
    }

    @Test
    void multipleInvalidParametersAreReportedTogether() {
        InvalidPageParameterException exception = assertThrows(InvalidPageParameterException.class,
                () -> PageQuery.parse("-1", "101"));
        assertEquals(Set.of("page", "size"), exception.getDetails().keySet());
        assertEquals("必须为大于等于 0 的整数", exception.getDetails().get("page"));
        assertEquals("必须为 1 到 100 之间的整数", exception.getDetails().get("size"));
    }

    @Test
    void offsetUsesLongArithmetic() {
        PageQuery query = PageQuery.parse("1000000", "100");
        assertEquals(100_000_000L, query.offset());
    }
}