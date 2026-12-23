import CategorizationReport from "../components/CategorizationReport";
import { useEffect, useRef, useState } from "react";
import MainLayout from "../layouts/MainLayout";
import TransactionTable from "../components/TransactionTable";
import TransactionForm from "../components/TransactionForm";

import {
    getTransactions,
    addTransaction,
    updateTransaction,
    deleteTransaction,
} from "../services/transactionService";

import { getCategories } from "../services/categoryService";

function Transactions() {
    const [transactions, setTransactions] = useState([]);
    const [categories, setCategories] = useState([]);

    const [showForm, setShowForm] = useState(false);
    const [selectedTransaction, setSelectedTransaction] = useState(null);

    const [search, setSearch] = useState("");
    const [categoryFilter, setCategoryFilter] = useState("");
    const [typeFilter, setTypeFilter] = useState("");

    const [currentPage, setCurrentPage] = useState(1);

    const [loading, setLoading] = useState(true);
    const [categoryLoading, setCategoryLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [deleting, setDeleting] = useState(false);

    const [error, setError] = useState("");
    const [categoryError, setCategoryError] = useState("");
    const [formError, setFormError] = useState("");
    const [success, setSuccess] = useState("");

    const [categoryRetry, setCategoryRetry] = useState(0);

    const mutationLock = useRef(false);
    const transactionRequest = useRef(0);

    const rowsPerPage = 10;

    // Convert API errors into readable messages.
    const getErrorMessage = (err, fallback) => {
        const detail = err.response?.data?.detail;

        if (typeof detail === "string") {
            return detail;
        }

        if (Array.isArray(detail)) {
            return detail
                .map((item) => item.msg || "Invalid value")
                .join(", ");
        }

        return fallback;
    };

    // Load transactions.
    const loadTransactions = async () => {
        const requestId = ++transactionRequest.current;

        setLoading(true);
        setError("");

        try {
            const data = await getTransactions();

            if (!Array.isArray(data)) {
                throw new Error("Invalid transaction response");
            }

            if (requestId !== transactionRequest.current) return;

            setTransactions(data);

        } catch (err) {
            if (requestId !== transactionRequest.current) return;

            setError(
                getErrorMessage(
                    err,
                    "Unable to load transactions. Please try again."
                )
            );

        } finally {
            if (requestId === transactionRequest.current) {
                setLoading(false);
            }
        }
    };

    useEffect(() => {
        loadTransactions();

        return () => {
            transactionRequest.current += 1;
        };
    }, []);

    // Load filter categories from backend.
    useEffect(() => {
        let active = true;

        const loadCategories = async () => {
            setCategoryLoading(true);
            setCategoryError("");
            setCategories([]);

            try {
                const data = await getCategories(typeFilter || null);

                if (
                    !Array.isArray(data) ||
                    !data.every((item) => typeof item === "string")
                ) {
                    throw new Error("Invalid category response");
                }

                if (!active) return;

                setCategories(data);

                setCategoryFilter((previous) =>
                    data.includes(previous) ? previous : ""
                );

            } catch (err) {
                if (!active) return;

                setCategoryFilter("");
                setCategoryError("Unable to load categories.");

            } finally {
                if (active) {
                    setCategoryLoading(false);
                }
            }
        };

        loadCategories();

        return () => {
            active = false;
        };

    }, [typeFilter, categoryRetry]);

    // Create or update a transaction.
    const handleSave = async (transaction) => {
        if (mutationLock.current) return;

        mutationLock.current = true;

        setSaving(true);
        setFormError("");
        setSuccess("");

        try {
            if (selectedTransaction) {
                if (Object.keys(transaction).length) {
                    await updateTransaction(selectedTransaction.id, transaction);
                }

                setSuccess("Transaction updated successfully.");

            } else {
                const created = await addTransaction(transaction);
                setSuccess(created.possible_duplicate_of != null
                    ? `Transaction saved. Possible duplicate of transaction #${created.possible_duplicate_of}; review both before deleting anything.`
                    : "Transaction added successfully.");
            }

            setShowForm(false);
            setSelectedTransaction(null);

            await loadTransactions();

        } catch (err) {

            setFormError(
                getErrorMessage(
                    err,
                    "Unable to save transaction. Please try again."
                )
            );

        } finally {
            mutationLock.current = false;
            setSaving(false);
        }
    };

    // Open transaction form for editing.
    const handleEdit = (transaction) => {
        if (mutationLock.current) return;

        setFormError("");
        setSuccess("");
        setSelectedTransaction(transaction);
        setShowForm(true);
    };

    // Delete a transaction.
    const handleDelete = async (id) => {
        if (mutationLock.current) return;

        if (!window.confirm("Delete this transaction?")) return;

        mutationLock.current = true;

        setDeleting(true);
        setError("");
        setSuccess("");

        try {
            await deleteTransaction(id);

            setSuccess("Transaction deleted successfully.");

            await loadTransactions();

        } catch (err) {

            setError(
                getErrorMessage(
                    err,
                    "Unable to delete transaction. Please try again."
                )
            );

        } finally {
            mutationLock.current = false;
            setDeleting(false);
        }
    };

    // Open an empty transaction form.
    const handleAdd = () => {
        if (mutationLock.current) return;

        setSelectedTransaction(null);
        setFormError("");
        setSuccess("");
        setShowForm(true);
    };

    const handleCloseForm = () => {
        if (mutationLock.current) return;

        setShowForm(false);
        setSelectedTransaction(null);
        setFormError("");
    };

    // Reset all filters.
    const clearFilters = () => {
        setSearch("");
        setCategoryFilter("");
        setTypeFilter("");
        setCurrentPage(1);
    };

    // Filter transactions safely.
    const normalizedSearch = search.trim().toLowerCase();

    const filteredTransactions = transactions.filter((transaction) => {
        const matchesSearch =
            (transaction.description ?? "")
                .toLowerCase()
                .includes(normalizedSearch);

        const matchesCategory =
            categoryFilter === "" ||
            transaction.category === categoryFilter;

        const matchesType =
            typeFilter === "" ||
            transaction.transaction_type === typeFilter;

        return (
            matchesSearch &&
            matchesCategory &&
            matchesType
        );
    });

    // Pagination.
    const totalPages = Math.max(
        1,
        Math.ceil(filteredTransactions.length / rowsPerPage)
    );

    const safeCurrentPage = Math.min(currentPage, totalPages);

    useEffect(() => {
        if (currentPage > totalPages) {
            setCurrentPage(totalPages);
        }
    }, [currentPage, totalPages]);

    const indexOfLast = safeCurrentPage * rowsPerPage;
    const indexOfFirst = indexOfLast - rowsPerPage;

    const currentTransactions = filteredTransactions.slice(
        indexOfFirst,
        indexOfLast
    );

    return (
        <MainLayout>

            {/* Page Header */}

            <div className="d-flex justify-content-between align-items-center mb-4">

                <h2>Transactions</h2>

                <button
                    className="btn btn-primary"
                    onClick={handleAdd}
                    disabled={saving || deleting}
                >
                    + Add Transaction
                </button>

            </div>

            <CategorizationReport revision={transactions} />
            {/* Success Message */}

            {success && (
                <div
                    className="alert alert-success alert-dismissible"
                    role="alert"
                >
                    {success}

                    <button
                        type="button"
                        className="btn-close"
                        aria-label="Dismiss"
                        onClick={() => setSuccess("")}
                    />
                </div>
            )}

            {/* Error Message */}

            {error && (
                <div className="alert alert-danger" role="alert">

                    {error}

                    <button
                        type="button"
                        className="btn btn-outline-danger btn-sm ms-3"
                        onClick={loadTransactions}
                        disabled={loading || saving || deleting}
                    >
                        Refresh Transactions
                    </button>

                </div>
            )}

            {/* Filters */}

            <div className="row g-3 mb-4">

                {/* Search */}

                <div className="col-md-3">

                    <input
                        className="form-control"
                        placeholder="Search Description..."
                        aria-label="Search transactions"
                        value={search}
                        onChange={(e) => {
                            setSearch(e.target.value);
                            setCurrentPage(1);
                        }}
                    />

                </div>

                {/* Transaction Type */}

                <div className="col-md-3">

                    <select
                        className="form-select"
                        aria-label="Filter by transaction type"
                        value={typeFilter}
                        onChange={(e) => {
                            setTypeFilter(e.target.value);
                            setCategoryFilter("");
                            setCurrentPage(1);
                        }}
                    >
                        <option value="">All Types</option>
                        <option value="Income">Income</option>
                        <option value="Expense">Expense</option>
                    </select>

                </div>

                {/* Dynamic Category Filter */}

                <div className="col-md-3">

                    <select
                        className="form-select"
                        aria-label="Filter by category"
                        value={categoryFilter}
                        disabled={categoryLoading || !!categoryError}
                        onChange={(e) => {
                            setCategoryFilter(e.target.value);
                            setCurrentPage(1);
                        }}
                    >

                        <option value="">
                            {categoryLoading
                                ? "Loading Categories..."
                                : categoryError
                                    ? "Categories Unavailable"
                                    : "All Categories"}
                        </option>

                        {categories.map((category) => (
                            <option
                                key={category}
                                value={category}
                            >
                                {category}
                            </option>
                        ))}

                    </select>

                    {categoryError && (
                        <div className="mt-1">

                            <small className="text-danger">
                                {categoryError}
                            </small>

                            <button
                                type="button"
                                className="btn btn-link btn-sm"
                                onClick={() =>
                                    setCategoryRetry((count) => count + 1)
                                }
                            >
                                Retry
                            </button>

                        </div>
                    )}

                </div>

                {/* Clear Filters */}

                <div className="col-md-3">

                    <button
                        className="btn btn-outline-secondary w-100"
                        onClick={clearFilters}
                    >
                        Clear Filters
                    </button>

                </div>

            </div>

            {/* Transaction Count */}

            {!loading && (
                <div className="text-muted small mb-3">

                    Showing {filteredTransactions.length} of{" "}
                    {transactions.length} transactions

                </div>
            )}

            {/* Transaction Table */}

            {loading ? (

                <div className="text-center py-5">

                    <div
                        className="spinner-border text-primary"
                        role="status"
                    >
                        <span className="visually-hidden">
                            Loading transactions...
                        </span>
                    </div>

                    <p className="text-muted mt-3">
                        Loading transactions...
                    </p>

                </div>

            ) : filteredTransactions.length === 0 ? (

                <div className="text-center py-5 border rounded">

                    <h5>No transactions found</h5>

                    <p className="text-muted mb-0">
                        {transactions.length === 0
                            ? "No transactions are available."
                            : "Try changing your search or filters."}
                    </p>

                </div>

            ) : (

                <TransactionTable
                    transactions={currentTransactions}
                    onEdit={handleEdit}
                    onDelete={handleDelete}
                />

            )}

            {/* Pagination */}

            {!loading && filteredTransactions.length > 0 && (

                <div className="d-flex justify-content-center mt-3">

                    <button
                        className="btn btn-outline-primary me-2"
                        disabled={safeCurrentPage <= 1}
                        onClick={() =>
                            setCurrentPage(safeCurrentPage - 1)
                        }
                    >
                        Previous
                    </button>

                    <span className="align-self-center">

                        Page {safeCurrentPage} of {totalPages}

                    </span>

                    <button
                        className="btn btn-outline-primary ms-2"
                        disabled={safeCurrentPage >= totalPages}
                        onClick={() =>
                            setCurrentPage(safeCurrentPage + 1)
                        }
                    >
                        Next
                    </button>

                </div>

            )}

            {/* Transaction Modal */}

            <TransactionForm
                show={showForm}
                onClose={handleCloseForm}
                onSave={handleSave}
                transaction={selectedTransaction}
                saving={saving}
                error={formError}
            />

        </MainLayout>
    );
}

export default Transactions;