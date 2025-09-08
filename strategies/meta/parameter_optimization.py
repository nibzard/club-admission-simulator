"""
Modular Parameter Optimization Framework
Provides tunable parameter support for any strategy with automatic optimization
"""

import json
import os
import random
import math
from typing import Dict, Any, List, Tuple, Optional, Union, Callable
from dataclasses import dataclass, asdict
from datetime import datetime
from abc import ABC, abstractmethod
from enum import Enum
import copy


class ParameterType(Enum):
    """Types of parameters that can be optimized."""
    FLOAT = "float"
    INT = "int" 
    BOOLEAN = "boolean"
    CATEGORICAL = "categorical"


@dataclass
class ParameterDefinition:
    """Defines a tunable parameter with constraints and metadata."""
    name: str
    param_type: ParameterType
    default_value: Any
    min_value: Optional[Union[int, float]] = None
    max_value: Optional[Union[int, float]] = None
    step: Optional[Union[int, float]] = None
    categories: Optional[List[Any]] = None
    description: str = ""
    
    def __post_init__(self):
        """Validate parameter definition."""
        if self.param_type in [ParameterType.FLOAT, ParameterType.INT]:
            if self.min_value is None or self.max_value is None:
                raise ValueError(f"Numeric parameter {self.name} must have min_value and max_value")
        elif self.param_type == ParameterType.CATEGORICAL:
            if not self.categories:
                raise ValueError(f"Categorical parameter {self.name} must have categories list")
    
    def sample_value(self) -> Any:
        """Generate a random valid value for this parameter."""
        if self.param_type == ParameterType.FLOAT:
            return random.uniform(self.min_value, self.max_value)
        elif self.param_type == ParameterType.INT:
            return random.randint(int(self.min_value), int(self.max_value))
        elif self.param_type == ParameterType.BOOLEAN:
            return random.choice([True, False])
        elif self.param_type == ParameterType.CATEGORICAL:
            return random.choice(self.categories)
        return self.default_value
    
    def validate_value(self, value: Any) -> bool:
        """Check if a value is valid for this parameter."""
        try:
            if self.param_type == ParameterType.FLOAT:
                return isinstance(value, (int, float)) and self.min_value <= value <= self.max_value
            elif self.param_type == ParameterType.INT:
                return isinstance(value, int) and self.min_value <= value <= self.max_value
            elif self.param_type == ParameterType.BOOLEAN:
                return isinstance(value, bool)
            elif self.param_type == ParameterType.CATEGORICAL:
                return value in self.categories
        except (TypeError, ValueError):
            return False
        return False


@dataclass
class OptimizationResult:
    """Result of parameter optimization."""
    best_params: Dict[str, Any]
    best_score: float  # Lower is better (rejections)
    total_evaluations: int
    improvement_history: List[Tuple[int, float, Dict[str, Any]]]
    optimization_time: float
    strategy_name: str
    timestamp: str


class ParameterOptimizer(ABC):
    """Base class for different parameter optimization algorithms."""
    
    def __init__(self, parameter_definitions: List[ParameterDefinition]):
        self.parameter_definitions = {p.name: p for p in parameter_definitions}
        self.evaluation_count = 0
        
    @abstractmethod
    def optimize(self, 
                 evaluation_function: Callable[[Dict[str, Any]], float],
                 max_evaluations: int = 100,
                 target_score: Optional[float] = None) -> OptimizationResult:
        """Run optimization to find best parameters."""
        pass
    
    def sample_parameters(self) -> Dict[str, Any]:
        """Sample random valid parameters."""
        return {name: param_def.sample_value() 
                for name, param_def in self.parameter_definitions.items()}


class RandomSearchOptimizer(ParameterOptimizer):
    """Random search optimization algorithm."""
    
    def optimize(self, 
                 evaluation_function: Callable[[Dict[str, Any]], float],
                 max_evaluations: int = 100,
                 target_score: Optional[float] = None) -> OptimizationResult:
        
        start_time = datetime.now()
        best_score = float('inf')
        best_params = {}
        improvement_history = []
        
        for i in range(max_evaluations):
            # Sample random parameters
            params = self.sample_parameters()
            
            # Evaluate
            score = evaluation_function(params)
            self.evaluation_count += 1
            
            # Track improvement
            if score < best_score:
                best_score = score
                best_params = copy.deepcopy(params)
                improvement_history.append((i, score, copy.deepcopy(params)))
                print(f"Evaluation {i+1}: New best score {score:.1f}")
                
                # Early stopping if target reached
                if target_score and score <= target_score:
                    print(f"Target score {target_score} reached!")
                    break
        
        optimization_time = (datetime.now() - start_time).total_seconds()
        
        return OptimizationResult(
            best_params=best_params,
            best_score=best_score,
            total_evaluations=self.evaluation_count,
            improvement_history=improvement_history,
            optimization_time=optimization_time,
            strategy_name="",  # Will be set by caller
            timestamp=datetime.now().isoformat()
        )


class EvolutionaryOptimizer(ParameterOptimizer):
    """Evolutionary algorithm for parameter optimization."""
    
    def __init__(self, parameter_definitions: List[ParameterDefinition], 
                 population_size: int = 20, mutation_rate: float = 0.1):
        super().__init__(parameter_definitions)
        self.population_size = population_size
        self.mutation_rate = mutation_rate
    
    def optimize(self, 
                 evaluation_function: Callable[[Dict[str, Any]], float],
                 max_evaluations: int = 100,
                 target_score: Optional[float] = None) -> OptimizationResult:
        
        start_time = datetime.now()
        best_score = float('inf')
        best_params = {}
        improvement_history = []
        
        # Initialize population
        population = [self.sample_parameters() for _ in range(self.population_size)]
        scores = [evaluation_function(params) for params in population]
        self.evaluation_count += len(scores)
        
        # Track initial best
        min_idx = scores.index(min(scores))
        if scores[min_idx] < best_score:
            best_score = scores[min_idx]
            best_params = copy.deepcopy(population[min_idx])
            improvement_history.append((0, best_score, copy.deepcopy(best_params)))
        
        generation = 0
        while self.evaluation_count < max_evaluations:
            generation += 1
            
            # Selection: keep top 50%
            sorted_indices = sorted(range(len(scores)), key=lambda i: scores[i])
            survivors = [population[i] for i in sorted_indices[:self.population_size // 2]]
            survivor_scores = [scores[i] for i in sorted_indices[:self.population_size // 2]]
            
            # Reproduction: crossover + mutation to fill population
            new_population = survivors[:]
            new_scores = survivor_scores[:]
            
            while len(new_population) < self.population_size and self.evaluation_count < max_evaluations:
                # Select two random parents from survivors
                parent1 = random.choice(survivors)
                parent2 = random.choice(survivors)
                
                # Crossover
                child = self._crossover(parent1, parent2)
                
                # Mutation
                if random.random() < self.mutation_rate:
                    child = self._mutate(child)
                
                # Evaluate child
                child_score = evaluation_function(child)
                self.evaluation_count += 1
                
                new_population.append(child)
                new_scores.append(child_score)
                
                # Check for improvement
                if child_score < best_score:
                    best_score = child_score
                    best_params = copy.deepcopy(child)
                    improvement_history.append((self.evaluation_count, best_score, copy.deepcopy(best_params)))
                    print(f"Generation {generation}: New best score {best_score:.1f}")
                    
                    if target_score and best_score <= target_score:
                        break
            
            population = new_population
            scores = new_scores
            
            if target_score and best_score <= target_score:
                break
        
        optimization_time = (datetime.now() - start_time).total_seconds()
        
        return OptimizationResult(
            best_params=best_params,
            best_score=best_score,
            total_evaluations=self.evaluation_count,
            improvement_history=improvement_history,
            optimization_time=optimization_time,
            strategy_name="",
            timestamp=datetime.now().isoformat()
        )
    
    def _crossover(self, parent1: Dict[str, Any], parent2: Dict[str, Any]) -> Dict[str, Any]:
        """Create child by combining parent parameters."""
        child = {}
        for param_name in parent1.keys():
            # Randomly choose from parent1 or parent2
            child[param_name] = random.choice([parent1[param_name], parent2[param_name]])
        return child
    
    def _mutate(self, individual: Dict[str, Any]) -> Dict[str, Any]:
        """Mutate an individual by changing some parameters."""
        mutated = copy.deepcopy(individual)
        
        # Mutate each parameter with some probability
        for param_name, param_def in self.parameter_definitions.items():
            if random.random() < 0.3:  # 30% chance to mutate each parameter
                mutated[param_name] = param_def.sample_value()
        
        return mutated


class ParameterStorage:
    """Handles persistent storage of optimized parameters."""
    
    def __init__(self, storage_dir: str = "strategies/meta/optimized_params"):
        self.storage_dir = storage_dir
        os.makedirs(storage_dir, exist_ok=True)
    
    def save_optimization_result(self, strategy_name: str, result: OptimizationResult) -> str:
        """Save optimization result to file."""
        result.strategy_name = strategy_name
        filename = f"{strategy_name}_optimization.json"
        filepath = os.path.join(self.storage_dir, filename)
        
        try:
            with open(filepath, 'w') as f:
                json.dump(asdict(result), f, indent=2, default=str)
            return filepath
        except Exception as e:
            print(f"Failed to save optimization result: {e}")
            return ""
    
    def load_best_parameters(self, strategy_name: str) -> Optional[Dict[str, Any]]:
        """Load best known parameters for a strategy."""
        filename = f"{strategy_name}_optimization.json"
        filepath = os.path.join(self.storage_dir, filename)
        
        try:
            if os.path.exists(filepath):
                with open(filepath, 'r') as f:
                    data = json.load(f)
                    return data.get('best_params', {})
        except Exception as e:
            print(f"Failed to load parameters for {strategy_name}: {e}")
        
        return None
    
    def get_optimization_history(self, strategy_name: str) -> Optional[OptimizationResult]:
        """Load full optimization history for a strategy."""
        filename = f"{strategy_name}_optimization.json"
        filepath = os.path.join(self.storage_dir, filename)
        
        try:
            if os.path.exists(filepath):
                with open(filepath, 'r') as f:
                    data = json.load(f)
                    return OptimizationResult(**data)
        except Exception as e:
            print(f"Failed to load optimization history for {strategy_name}: {e}")
        
        return None


class OptimizationEngine:
    """Main engine that coordinates parameter optimization for strategies."""
    
    def __init__(self, storage: Optional[ParameterStorage] = None):
        self.storage = storage or ParameterStorage()
        
    def optimize_strategy(self,
                         strategy_class,
                         parameter_definitions: List[ParameterDefinition],
                         evaluation_function: Callable[[Any], float],  # Takes strategy instance, returns score
                         optimizer_type: str = "random",
                         max_evaluations: int = 100,
                         target_score: Optional[float] = None,
                         **optimizer_kwargs) -> OptimizationResult:
        """
        Optimize parameters for a strategy.
        
        Args:
            strategy_class: The strategy class to optimize
            parameter_definitions: List of parameters to optimize
            evaluation_function: Function that takes strategy instance and returns score (lower = better)
            optimizer_type: "random", "evolutionary", etc.
            max_evaluations: Maximum number of evaluations
            target_score: Stop if this score is reached
            **optimizer_kwargs: Additional arguments for optimizer
        """
        
        # Create optimizer
        if optimizer_type == "random":
            optimizer = RandomSearchOptimizer(parameter_definitions)
        elif optimizer_type == "evolutionary":
            optimizer = EvolutionaryOptimizer(parameter_definitions, **optimizer_kwargs)
        else:
            raise ValueError(f"Unknown optimizer type: {optimizer_type}")
        
        def param_evaluation_function(params: Dict[str, Any]) -> float:
            """Wrapper that creates strategy instance with params and evaluates it."""
            # Create strategy instance
            strategy = strategy_class()
            
            # Apply parameters
            for param_name, param_value in params.items():
                setattr(strategy, param_name, param_value)
            
            # Evaluate strategy
            return evaluation_function(strategy)
        
        # Run optimization
        print(f"Starting {optimizer_type} optimization for {strategy_class.__name__}")
        print(f"Optimizing {len(parameter_definitions)} parameters over {max_evaluations} evaluations")
        
        result = optimizer.optimize(
            param_evaluation_function, 
            max_evaluations=max_evaluations,
            target_score=target_score
        )
        
        # Save result
        self.storage.save_optimization_result(strategy_class.__name__, result)
        
        print(f"Optimization complete!")
        print(f"Best score: {result.best_score:.1f}")
        print(f"Best parameters: {result.best_params}")
        print(f"Total evaluations: {result.total_evaluations}")
        
        return result