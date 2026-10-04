import { useEffect, useState } from "react";
import MainLayout from "../layouts/MainLayout";
import TransactionTable from "../components/TransactionTable";
import TransactionForm from "../components/TransactionForm";

import {
    getTransactions,
    addTransaction,
    updateTransaction,
    deleteTransaction,
} from "../services/transactionService";

function Transactions() {
    const [transactions, setTransactions] = useState([]);
    const [showForm, setShowForm] = useState(false);
    const [selectedTransaction, setSelectedTransaction] = useState(null);
    const [search, setSearch] = useState("");
    const [categoryFilter, setCategoryFilter] = useState("");
    const [typeFilter, setTypeFilter] = useState("");
    const [currentPage, setCurrentPage] = useState(1);
    const rowsPerPage = 10;

    useEffect(() => {
        loadTransactions();
    }, []);

    const loadTransactions = async () => {
        const data = await getTransactions();
        setTransactions(data);
    };

    const handleSave = async (transaction) => {
        try {
            if (selectedTransaction) {
                await updateTransaction(selectedTransaction.id, transaction);
            } else {
                await addTransaction(transaction);
            }

            setShowForm(false);
            setSelectedTransaction(null);
            loadTransactions();
        } catch (err) {
            console.error(err);
        }
    };

    const handleEdit = (transaction) => {
        setSelectedTransaction(transaction);
        setShowForm(true);
    };

    const handleDelete = async (id) => {
        if (!window.confirm("Delete this transaction?")) return;

        await deleteTransaction(id);

        loadTransactions();
    };
    const filteredTransactions = transactions.filter((t) => {

    const matchesSearch =
        t.description.toLowerCase().includes(search.toLowerCase());

    const matchesCategory =
        categoryFilter === "" ||
        t.category.toLowerCase().includes(categoryFilter.toLowerCase());

    const matchesType =
        typeFilter === "" ||
        t.transaction_type === typeFilter;

    return matchesSearch && matchesCategory && matchesType;

});

const indexOfLast = currentPage * rowsPerPage;
const indexOfFirst = indexOfLast - rowsPerPage;

const currentTransactions =
    filteredTransactions.slice(indexOfFirst, indexOfLast);

const totalPages = Math.ceil(
    filteredTransactions.length / rowsPerPage
);
    return (
        <MainLayout>

            <div className="d-flex justify-content-between align-items-center mb-4">

              <h2>Transactions</h2>

              <button
                className="btn btn-primary"
                onClick={() => {
                  setSelectedTransaction(null);
                  setShowForm(true);
                }}
              >
                + Add Transaction
              </button>

            </div>

            <div className="row mb-4">

    {/* Search */}

    <div className="col-md-3">

        <input
            className="form-control"
            placeholder="🔍 Search Description..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
        />

    </div>

    {/* Category */}

    <div className="col-md-3">

        <select
            className="form-select"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
        >
            <option value="">All Categories</option>

            <option value="Food">Food</option>
            <option value="Shopping">Shopping</option>
            <option value="Transportation">Transportation</option>
            <option value="Utilities">Utilities</option>
            <option value="Entertainment">Entertainment</option>
            <option value="Healthcare">Healthcare</option>
            <option value="Education">Education</option>
            <option value="Salary">Salary</option>
            <option value="Investment">Investment</option>
            <option value="Bills">Bills</option>
            <option value="Travel">Travel</option>
            <option value="Personal & Gifts">Personal & Gifts</option>
            <option value="Cash Withdrawal">Cash Withdrawal</option>
            <option value="Others">Others</option>

        </select>

    </div>

    {/* Transaction Type */}

    <div className="col-md-3">

        <select
            className="form-select"
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
        >
            <option value="">All Types</option>
            <option value="Income">Income</option>
            <option value="Expense">Expense</option>
        </select>

    </div>

    {/* Clear Filters */}

    <div className="col-md-3">

        <button
            className="btn btn-outline-secondary w-100"
            onClick={() => {
                setSearch("");
                setCategoryFilter("");
                setTypeFilter("");
                setCurrentPage(1);
            }}
        >
            Clear Filters
        </button>

    </div>

</div>

            <TransactionTable
                transactions={currentTransactions}
                onEdit={handleEdit}
                onDelete={handleDelete}
            />

            <div className="d-flex justify-content-center mt-3">

              <button
                className="btn btn-outline-primary me-2"
                disabled={currentPage === 1}
                onClick={() => setCurrentPage(currentPage - 1)}
              >
                Previous
              </button>

              <span className="align-self-center">

                Page {currentPage} of {totalPages || 1}

              </span>

              <button
                className="btn btn-outline-primary ms-2"
                disabled={currentPage === totalPages || totalPages === 0}
                onClick={() => setCurrentPage(currentPage + 1)}
              >
                Next
              </button>

            </div>

            <TransactionForm
                show={showForm}
                onClose={() => setShowForm(false)}
                onSave={handleSave}
                transaction={selectedTransaction}
            />

        </MainLayout>
    );
}

export default Transactions;