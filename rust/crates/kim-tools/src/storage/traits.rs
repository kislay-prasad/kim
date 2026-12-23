//! MemoryBackend trait for all storage backends.

use kim_core::{KimError, RetrievalResult};
use serde_json::Value;

pub trait MemoryBackend: Send + Sync {
    fn backend_id(&self) -> &str;
    fn store(
        &self,
        content: &str,
        source: &str,
        metadata: Option<&Value>,
    ) -> Result<String, KimError>;
    fn retrieve(
        &self,
        query: &str,
        top_k: usize,
    ) -> Result<Vec<RetrievalResult>, KimError>;
    fn delete(&self, doc_id: &str) -> Result<bool, KimError>;
    fn clear(&self) -> Result<(), KimError>;
    fn count(&self) -> Result<usize, KimError>;
}
